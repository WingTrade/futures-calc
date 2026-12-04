# -*- coding: utf-8 -*-
"""换月锚定与前端「切月中」判定的回归测试。

运行：python -m unittest -v test_rollover.py
前端测试需要 Node.js；未安装时只跳过该组，不影响 Python 判定测试。
"""

from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import fetch


NOW = datetime(2026, 10, 30, 20, 30)


def quote(last, prev_settle=790.0, volume=12345.0,
          time='20:00:00', date='2026-10-30'):
    return {
        'last': last,
        'prev_settle': prev_settle,
        'volume': volume,
        'time': time,
        'date': date,
    }


class SnapshotGapTests(unittest.TestCase):
    def test_full_datetime_difference_never_wraps(self):
        main = quote(800, time='20:00:00', date='2026-10-30')
        cases = [
            ('数日前旧报价', quote(800, time='19:59:00', date='2026-10-28'), 2881.0),
            ('近一天前旧报价', quote(800, time='20:01:00', date='2026-10-29'), 1439.0),
            ('跨午夜正向差', quote(800, time='00:01:00', date='2026-10-31'), 241.0),
            ('跨午夜反向差', quote(800, time='23:59:00', date='2026-10-29'), 1201.0),
        ]
        for name, candidate, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(fetch._snap_gap_min(candidate, main), expected)

    def test_invalid_datetime_is_unknown(self):
        main = quote(800)
        self.assertIsNone(fetch._snap_gap_min(quote(800, date=''), main))
        self.assertIsNone(fetch._snap_gap_min(quote(800, time=''), main))


class SnapshotParsingTests(unittest.TestCase):
    @patch('fetch.http_get')
    def test_copper_main_and_month_contract_share_units_and_volume(self, mock_get):
        """v1.24: 美铜改美分/磅口径 —— 新浪快照原值直用，主连与月份合约同尺度且保留成交量指纹。"""
        mock_get.return_value = (
            'var hq_str_hf_HG="652.456,,,,,,20:00:00,660.25,,12345,,,2026-10-30,";\n'
            'var hq_str_hf_HG2612="652.456,,,,,,20:00:00,660.25,,12345,,,2026-10-30,";'
        )
        snap = fetch.sina_snapshot(['hf_HG', 'hf_HG2612'])
        for code in ('hf_HG', 'hf_HG2612'):
            with self.subTest(code=code):
                self.assertAlmostEqual(snap[code]['last'], 652.456)
                self.assertAlmostEqual(snap[code]['prev_settle'], 660.25)
                self.assertEqual(snap[code]['volume'], 12345.0)

    @patch('fetch.http_get')
    def test_bad_last_only_skips_its_own_record(self, mock_get):
        mock_get.return_value = (
            'var hq_str_hf_CL="BAD,,,,,,20:00:00,88,,123,,,2026-10-30,";\n'
            'var hq_str_hf_FEF="89.42,,,,,,20:00:00,89.29,,123,,,2026-10-30,";'
        )
        snap = fetch.sina_snapshot(['hf_CL', 'hf_FEF'])
        self.assertNotIn('hf_CL', snap)
        self.assertEqual(snap['hf_FEF']['last'], 89.42)


class MinlineParsingTests(unittest.TestCase):
    @patch('fetch.http_get')
    def test_legacy_rows_roll_forward_across_midnight(self, mock_get):
        payload = {'result': {'data': {'minLine_1d': [
            ['2026-11-26', 'x', 'x', 'x', '23:59', '89.42'],
            ['00:01', '89.50'],
        ]}}}
        mock_get.return_value = 'var d=(' + json.dumps(payload) + ');'
        bars = fetch.sina_minline_today('FEF')
        self.assertEqual(bars, [
            (datetime(2026, 11, 26, 23, 59), 89.42),
            (datetime(2026, 11, 27, 0, 1), 89.50),
        ])


class RolloverFreshnessTests(unittest.TestCase):
    def test_close_channel_rejects_stale_intraday_table(self):
        bars = [(datetime(2026, 10, 30, 19, i), 98.0 + i) for i in range(3)]
        fresh_now = datetime(2026, 10, 30, 19, 30)
        level, _gap, _why = fetch.rollover_suspect_close(bars, 105, 100, now=fresh_now)
        self.assertEqual(level, 'fix')
        stale_now = fresh_now + timedelta(minutes=3)
        self.assertEqual(fetch.rollover_suspect_close(bars, 105, 100, now=stale_now),
                         (None, None, ''))


class MonthKlineTests(unittest.TestCase):
    @patch('fetch.http_get')
    def test_invalid_and_future_bars_do_not_set_range(self, mock_get):
        arr = [
            {'date': '2026-11-24', 'low': 100, 'high': 110},
            {'date': '2026-11-25', 'low': 120, 'high': 110},
            {'date': '2026-11-27', 'low': 1, 'high': 200},
            {'date': '2026-11-26', 'low': 105, 'high': 115},
        ]
        mock_get.return_value = 'var d=(' + json.dumps(arr) + ');'
        from datetime import date as _date
        self.assertEqual(fetch.month_kline_range(
            'FEF2701', now=datetime(2026, 11, 26, 21, 17)),
            (100.0, 115.0, _date(2026, 11, 24), _date(2026, 11, 26)))

    @patch('fetch.http_get')
    def test_thin_contract_is_rejected_by_min_span(self, mock_get):
        """v1.28 ①：薄合约（low==high）会让调用方 _pad17=0，任何 close 都触发修正。"""
        arr = [
            {'date': '2026-11-25', 'low': 100, 'high': 100},
            {'date': '2026-11-26', 'low': 100, 'high': 100},
        ]
        mock_get.return_value = 'var d=(' + json.dumps(arr) + ');'
        self.assertIsNone(fetch.month_kline_range(
            'FEF2701', now=datetime(2026, 11, 26, 21, 17)),
            '跨度为 0 的薄合约必须被拒，否则自检会系统性误判')

    @patch('fetch.http_get')
    def test_narrow_but_nonzero_span_is_also_rejected(self, mock_get):
        """跨度 < 0.2%（与通道1/2 的 min_span 对齐）同样拒绝。"""
        arr = [
            {'date': '2026-11-25', 'low': 100.0, 'high': 100.1},
            {'date': '2026-11-26', 'low': 100.0, 'high': 100.1},
        ]
        mock_get.return_value = 'var d=(' + json.dumps(arr) + ');'
        self.assertIsNone(fetch.month_kline_range(
            'FEF2701', now=datetime(2026, 11, 26, 21, 17)))

    @patch('fetch.http_get')
    def test_wide_enough_span_returns_date_bounds(self, mock_get):
        """v1.28 ②：必须带回日期范围，供调用方校验参考点覆盖。"""
        arr = [
            {'date': '2026-11-25', 'low': 100, 'high': 110},
            {'date': '2026-11-26', 'low': 102, 'high': 112},
        ]
        mock_get.return_value = 'var d=(' + json.dumps(arr) + ');'
        lo, hi, first, last = fetch.month_kline_range(
            'FEF2701', now=datetime(2026, 11, 26, 21, 17))
        self.assertEqual((lo, hi), (100.0, 112.0))
        self.assertEqual(first, datetime(2026, 11, 25).date())
        self.assertEqual(last, datetime(2026, 11, 26).date())


class AtomicWriteTests(unittest.TestCase):
    def test_failed_write_preserves_previous_json_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'data.json'
            path.write_text('{"old": true}', encoding='utf-8')
            with patch('fetch.json.dump', side_effect=RuntimeError('disk full')):
                with self.assertRaises(RuntimeError):
                    fetch.write_json_atomic(str(path), {'new': True})
            self.assertEqual(path.read_text(encoding='utf-8'), '{"old": true}')
            self.assertEqual([p.name for p in Path(td).iterdir()], ['data.json'])


class EmCentUnitTests(unittest.TestCase):
    """v1.24: 东财美铜是美元/磅，入口必须 ×100 转美分，与新浪同口径。"""

    @patch('fetch.em_get_retry')
    def test_em_snapshot_scales_copper_to_cent(self, mock_get):
        import json as _json
        mock_get.return_value = _json.dumps({'data': {'diff': [
            {'f12': 'HG00Y', 'f2': 6.0135, 'f18': 6.0905},
            {'f12': 'CL00Y', 'f2': 87.5, 'f18': 88.0},     # 非美分品种不得被放大
        ]}})
        snap = fetch.em_snapshot(['101.HG00Y', '101.CL00Y'])
        self.assertAlmostEqual(snap['HG00Y']['last'], 601.35)
        self.assertAlmostEqual(snap['HG00Y']['prev_settle'], 609.05)
        self.assertAlmostEqual(snap['CL00Y']['last'], 87.5)


class ActiveContractTests(unittest.TestCase):
    def identify(self, main, candidates):
        with patch('fetch.sina_snapshot', return_value=candidates), \
                patch('fetch.time.sleep'):
            return fetch.sina_active_contracts({'hf_FEF': main}, NOW)

    def test_strong_candidates_scan_all_and_choose_exact_identity(self):
        """铁矿实录形态：2611 排前且近似，2612 才是字段完全一致的真主力。"""
        main = quote(800.0)
        candidates = {
            'hf_FEF2611': quote(800.8, prev_settle=789.0, volume=100.0),
            'hf_FEF2612': quote(800.0),
        }
        result = self.identify(main, candidates)
        self.assertEqual(result['FEF']['contract'], 'FEF2612')
        self.assertEqual(result['FEF']['prev_settle'], 790.0)
        self.assertNotEqual('FEF2611', result['FEF']['contract'],
                            '旧锚 2611 → 新锚 2612 应能被识别为真实换月')

    def test_weak_candidates_also_choose_best_score(self):
        main = quote(800.0)
        candidates = {
            'hf_FEF2611': quote(800.8, prev_settle=789.0, volume=100.0,
                                time='19:59:00'),
            'hf_FEF2612': quote(800.0, time='19:59:30'),
        }
        result = self.identify(main, candidates)
        self.assertEqual(result['FEF']['contract'], 'FEF2612')

    def test_fcpo_close_snapshot_near_price_is_not_contract_identity(self):
        """2026-11-02 收盘实录：2702 近价，但昨结和成交量都与主连不同。"""
        main = quote(4724.55, prev_settle=4748.0, volume=19444.0,
                     time='17:59:47', date='2026-11-02')
        candidates = {
            'hf_FCPO2701': quote(4648.80, prev_settle=4681.0, volume=91257.0,
                                 time='17:59:59', date='2026-11-02'),
            'hf_FCPO2702': quote(4732.24, prev_settle=4761.0, volume=35386.0,
                                 time='17:59:55', date='2026-11-02'),
            'hf_FCPO2703': quote(4800.72, prev_settle=4826.0, volume=39734.0,
                                 time='17:59:59', date='2026-11-02'),
        }
        self.assertEqual(self.identify(main, candidates), {},
                         '价差 0.163% 不能越过昨结、成交量双冲突单独认锚')

    def test_near_price_without_independent_fingerprint_never_anchors(self):
        main = quote(800.0, prev_settle=790.0, volume=12345.0)
        for name, candidate in [
            ('强判据时间命中', quote(800.8, prev_settle=789.0, volume=100.0)),
            ('弱判据时间命中', quote(800.8, prev_settle=789.0, volume=100.0,
                                   time='19:59:30')),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.identify(main, {'hf_FEF2612': candidate}), {})

    def test_weak_anchor_accepts_volume_as_independent_fingerprint(self):
        main = quote(800.0, prev_settle=790.0, volume=12345.0)
        candidate = quote(800.8, prev_settle=789.0, volume=12345.0,
                          time='19:59:30')
        result = self.identify(main, {'hf_FEF2612': candidate})
        self.assertEqual(result['FEF']['contract'], 'FEF2612')

    def test_stale_and_unverifiable_candidates_never_anchor(self):
        main = quote(800.0)
        cases = [
            ('数日前僵尸合约', quote(800.0, time='19:59:00', date='2026-10-28')),
            ('近一天前僵尸合约', quote(800.0, time='20:01:00', date='2026-10-29')),
            ('超过二十分钟', quote(800.0, time='19:39:59')),
            ('日期无法解析', quote(800.0, date='')),
        ]
        for name, stale in cases:
            with self.subTest(name=name):
                candidates = {
                    'hf_FEF2611': stale,
                    'hf_FEF2612': quote(810.0),  # 价差过大，不能锚定
                }
                self.assertEqual(self.identify(main, candidates), {})

    def test_fresh_exact_candidate_still_anchors(self):
        result = self.identify(quote(800.0), {'hf_FEF2612': quote(800.0)})
        self.assertEqual(result['FEF']['contract'], 'FEF2612')
        self.assertEqual(result['FEF']['date'], '2026-10-30')

    def test_zero_position_on_both_sides_is_not_identity_evidence(self):
        main = quote(800.0, volume=0)
        candidate = quote(800.0, prev_settle=789.0, volume=0)
        self.assertEqual(self.identify(main, {'hf_FEF2612': candidate}), {})


class KlineRecheckIntegrationTests(unittest.TestCase):
    """完整跑主流程，重放 2026-11-26 铁矿同值误标，而不是只测一个判断助手。"""

    def run_recheck(self, replay_price):
        fixed_now = datetime(2026, 11, 26, 21, 17)
        main_bars = [(fixed_now.replace(hour=15, minute=0), 89.42)]
        replay_bars = [(fixed_now.replace(hour=15, minute=0), replay_price)]
        previous = {
            'contracts': {'FEF': 'FEF2701'},
            'rows': [{'name': '新加坡铁矿石', 'close': 89.42, 'last': 87.725,
                      'ref': '11-26 15:00', 'ref_actual': '11-26 15:00', 'gap_min': 0}],
        }
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            def minline(symbol):
                return main_bars if symbol == 'FEF' else replay_bars
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('新加坡铁矿石', 'M23', None, 'hf_FEF')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar', return_value=({'2026-11-26'}, {'2026-11-25'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_FEF': quote(
                        87.725, prev_settle=89.29, volume=449123,
                        time='21:17:00', date='2026-11-26')}), \
                    patch('fetch.sina_active_contracts', return_value={'FEF': {
                        'contract': 'FEF2701', 'prev_settle': 89.29, 'date': '2026-11-26'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', side_effect=minline), \
                    patch('fetch.month_kline_range',
                          return_value=(87.50, 89.35,
                                        datetime(2026, 11, 25).date(),
                                        datetime(2026, 11, 26).date())), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(encoding='utf-8'))

    def test_same_replayed_price_does_not_invent_rollover(self):
        data = self.run_recheck(89.42)
        row = data['rows'][0]
        self.assertEqual(row['close'], 89.42)
        self.assertNotIn('roll', row)
        self.assertNotIn('roll_src', row)
        self.assertEqual(row['note'], '')
        self.assertEqual(row['ref_contract'], 'FEF2701')

    def test_real_contract_price_difference_still_fixes(self):
        data = self.run_recheck(89.10)
        row = data['rows'][0]
        self.assertEqual(row['close'], 89.10)
        self.assertEqual(row['roll'], 'fix')
        self.assertEqual(row['note'], '换月')


class FcpoSessionIntegrationTests(unittest.TestCase):
    """v1.26：马棕油 13:30 前与 21:00 前两档，完整主流程锁口径。"""

    def run_at(self, fixed_now, bars, last, quote_time):
        day = fixed_now.date().isoformat()
        previous = {'contracts': {'FCPO': 'FCPO2702'}, 'rows': []}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('马棕油', 'M23', '110.MPM00Y', 'hf_FCPO')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar', return_value=({day}, {'2026-11-26'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_FCPO': quote(
                        last, prev_settle=4050.0, volume=62003,
                        time=quote_time, date=day)}), \
                    patch('fetch.sina_active_contracts', return_value={'FCPO': {
                        'contract': 'FCPO2702', 'prev_settle': 4050.0, 'date': day}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=bars), \
                    patch('fetch.em_kline5', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(encoding='utf-8'))

    def test_before_1330_compares_1130_to_1230_close(self):
        bars = [
            (datetime(2026, 11, 27, 11, 29), 4098.0),
            (datetime(2026, 11, 27, 11, 30), 4100.0),
            (datetime(2026, 11, 27, 12, 29), 4140.0),
        ]
        data = self.run_at(datetime(2026, 11, 27, 12, 31, 6), bars, 4140.0, '12:29:59')
        row = data['rows'][0]
        self.assertEqual(data['mode'], 'm1130')
        self.assertEqual((row['close'], row['last'], row['chg']), (4100.0, 4140.0, 40.0))
        self.assertAlmostEqual(row['pct'], 40.0 / 4100.0 * 100)
        self.assertEqual(row['ref'], '11-27 11:30')
        self.assertEqual(row['ref_actual'], '11-27 11:30')

    def test_before_2100_compares_1500_to_1800_close(self):
        bars = [
            (datetime(2026, 11, 27, 11, 30), 4100.0),
            (datetime(2026, 11, 27, 12, 29), 4140.0),
            (datetime(2026, 11, 27, 15, 0), 4200.0),
            (datetime(2026, 11, 27, 17, 59), 4260.0),
        ]
        data = self.run_at(datetime(2026, 11, 27, 18, 1, 6), bars, 4260.0, '17:59:57')
        row = data['rows'][0]
        self.assertEqual(data['mode'], 'day')
        self.assertEqual((row['close'], row['last'], row['chg']), (4200.0, 4260.0, 60.0))
        self.assertAlmostEqual(row['pct'], 60.0 / 4200.0 * 100)
        self.assertEqual(row['ref'], '11-27 15:00')
        self.assertEqual(row['ref_actual'], '11-27 15:00')

    def test_close_capture_and_backup_crons_are_registered(self):
        workflow = (Path(__file__).parent / '.github' / 'workflows' / 'fetch.yml').read_text(
            encoding='utf-8')
        for cron in ('0 4 * * *', '40 4 * * 1-5',
                     '30 9 * * 1-5', '10 10 * * 1-5'):
            with self.subTest(cron=cron):
                self.assertIn(f"- cron: '{cron}'", workflow)


JS_HARNESS = r'''
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(process.argv[1], 'utf8');
function extract(startMarker, endMarker) {
  const start = html.indexOf(startMarker);
  const end = html.indexOf(endMarker, start);
  assert(start >= 0 && end > start, '无法提取前端函数: ' + startMarker);
  return html.slice(start, end);
}
vm.runInThisContext(
  'var NAME2CODE = {};\n' +
  extract('function sinaCodeOf(r){', 'function quoteOf(r){') + '\n' +
  extract('function prevFingerprintMark(r){', '/* 最新价来源标记')
);
var ANCHOR_STALE_MS = 600000;
var state = { ap: null, apTs: 0 };
var row = {
  code: 'hf_RS', ref_contract: 'RS2703', ref_prev: 1,
  ref_prev_date: '2026-10-30'
};
function fresh(mainPrev, anchorPrev) {
  state.apTs = Date.now();
  state.ap = {
    hf_RS: { prev: mainPrev, prevDate: '2026-10-30' },
    hf_RS2703: { prev: anchorPrev, prevDate: '2026-10-30' }
  };
}
function noMark(name) {
  assert.strictEqual(prevFingerprintMark(row), null, name);
}

// 缓存先渲染、锚快照尚未返回：旧版会拿 ref_prev 猜，现版必须静默。
noMark('初始化/切回前台首轮渲染不得闪标');
fresh(20, 20);
noMark('同请求主连与锚合约昨结相同，即使 ref_prev 不同也不误报');
state.ap = null;
noMark('中转失败且没有证据时不亮标');
fresh(20, 20);
state.apTs = Date.now() - ANCHOR_STALE_MS;
noMark('证据过期后不亮标');
fresh(20, 20);
delete state.ap.hf_RS2703;
noMark('锚合约空壳/缺失时不亮标');
fresh(20, 20);
state.ap.hf_RS.prevDate = '2026-10-29';
noMark('交易日不同不比较');
fresh(20, 20);
state.ap.hf_RS2703.prevDate = '';
noMark('交易日缺失不比较');
fresh(20.01, 20);
noMark('不超过 0.1% 不打扰');
fresh(21, 20);
const mark = prevFingerprintMark(row);
assert(mark && mark.mark === '切月中', '真实主连/锚合约脱节必须亮标');
assert(mark.markTip.includes('RS2703'), '提示必须指名锚合约');
assert(mark.markTip.includes('5.00%'), '提示必须给出确证差值');
console.log('前端切月中判定：10 个场景通过');
'''


@unittest.skipUnless(shutil.which('node'), '前端回归测试需要 Node.js')
class FrontendFingerprintTests(unittest.TestCase):
    def test_cutover_requires_fresh_same_request_evidence(self):
        from pathlib import Path
        index = Path(__file__).with_name('index.html')
        result = subprocess.run(
            [shutil.which('node'), '-e', JS_HARNESS, str(index)],
            capture_output=True, text=True, encoding='utf-8', timeout=20,
        )
        self.assertEqual(result.returncode, 0,
                         msg=result.stdout + '\n' + result.stderr)
        self.assertIn('10 个场景通过', result.stdout)


# v2.27（2026-11-20 马棕油/日橡胶起始价「—」事故）：分时表取点的日期归属。
# 表头日期是「交易日」，而交易日的第一个分钟点发生在【前一晚】（马棕油 21:00、日橡胶 16:00 开盘）。
# 旧实现把表头日期当首点日期 → 整表偏移一天，目标日的点在遍历第一步就 break，取价返回 null。
POINTS_HARNESS = r'''
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(process.argv[1], 'utf8');
function extract(startMarker, endMarker) {
  const start = html.indexOf(startMarker);
  const end = html.indexOf(endMarker, start);
  assert(start >= 0 && end > start, '无法提取前端函数: ' + startMarker);
  return html.slice(start, end);
}
vm.runInThisContext(
  'function pad2(n){ return (n<10?"0":"") + n; }\n' +
  extract('function stampDateOf(e){', '/* 取 ≤ 目标') + '\n' +
  extract('function pickPoint(pts, dateKey, targetMin){', '/* ---------- 缓存与状态判定')
);

// ① 马棕油式：表头 11-20（交易日），首笔实际是 11-19 21:00（夜盘）
const fcpo = [
  ["2026-11-20","4333.000","bmd","","21:00","4332.300","251","62003","4331.621","2026-11-19 21:00:00"],
  ["21:01","4345.640","232","62003","4337.487","2026-11-19 21:01:00"],
  ["23:29","4368.200","0","62003","4360.000","2026-11-19 23:29:00"],
  ["10:30","4380.000","0","62003","4380.000","2026-11-20 10:30:00"],
  ["11:30","4305.390","0","62003","4305.390","2026-11-20 11:30:00"],
  ["11:31","4299.020","0","62003","4299.020","2026-11-20 11:31:00"]
];
const pts = buildPoints(fcpo);
assert.strictEqual(pts[0].date, '2026-11-19', '表首笔属于前一晚，必须按行内时间戳定日期');
assert.strictEqual(pts[pts.length - 1].date, '2026-11-20', '当天日盘不得被推成次日');
const hit = pickPoint(pts, '2026-11-20', 690);
assert(hit && hit.min === 690 && hit.price === 4305.39, '11:30 节点必须取到当天那一笔');
const before = pickPoint(pts, '2026-11-20', 689);
assert(before && before.min === 630, '节点之前取 10:30 那笔，不能跨到前一天夜盘');

// ② 日橡胶式：表头 11-20，首笔 11-19 16:00（夜盘更早），同样不得偏移
const rss3 = [
  ["2026-11-20","422.800","tocom","","16:00","423.100","2","2287","423.100","2026-11-19 16:00:00"],
  ["16:01","423.000","1","2287","423.067","2026-11-19 16:01:00"],
  ["09:00","420.000","1","2287","421.000","2026-11-20 09:00:00"],
  ["11:29","423.759","1","2287","423.500","2026-11-20 11:29:00"]
];
const rp = buildPoints(rss3);
const rh = pickPoint(rp, '2026-11-20', 690);
assert(rh && rh.price === 423.759, '日橡胶 11:30 取 11:29 那笔');

// ③ 无行内时间戳的旧格式：仍按"时钟倒退 → 次日"推断，不因新逻辑失效
const legacy = [
  ["2026-11-19","18.040","nybot","","16:30","17.954","1541","0","17.981"],
  ["16:31","18.019","808","0","17.982"],
  ["23:59","17.560","0","0","17.560"],
  ["15:30","17.300","0","0","17.300"]
];
const lp = buildPoints(legacy);
assert.strictEqual(lp[0].date, '2026-11-19');
assert.strictEqual(lp[lp.length - 1].date, '2026-11-20', '时钟倒退仍应推断为次日');
assert.strictEqual(pickPoint(lp, '2026-11-20', 960).price, 17.3);
console.log('分时取点日期归属：3 类场景通过');
'''


@unittest.skipUnless(shutil.which('node'), '前端回归测试需要 Node.js')
class FrontendMinlinePointTests(unittest.TestCase):
    def test_points_use_row_timestamp_not_session_header_date(self):
        from pathlib import Path
        index = Path(__file__).with_name('index.html')
        result = subprocess.run(
            [shutil.which('node'), '-e', POINTS_HARNESS, str(index)],
            capture_output=True, text=True, encoding='utf-8', timeout=20,
        )
        self.assertEqual(result.returncode, 0,
                         msg=result.stdout + '\n' + result.stderr)
        self.assertIn('3 类场景通过', result.stdout)


FCPO_VISIBILITY_HARNESS = r'''
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(process.argv[1], 'utf8');
function extract(startMarker, endMarker) {
  const start = html.indexOf(startMarker);
  const end = html.indexOf(endMarker, start);
  assert(start >= 0 && end > start, '无法提取前端函数: ' + startMarker);
  return html.slice(start, end);
}
var fakeNow = { wd:5, h:11, min:30 };
Date = function(){ return {
  getDay:function(){ return fakeNow.wd; },
  getHours:function(){ return fakeNow.h; },
  getMinutes:function(){ return fakeNow.min; }
}; };
vm.runInThisContext(
  extract('function fpoVisible(){', 'function a50Visible(){') + '\n' +
  extract('function expectMode(){', 'function probeNode(mode){')
);
const cases = [
  [11,30,true,'m1130'], [12,30,true,'m1130'], [13,29,true,'m1130'],
  [18,0,true,'day'], [20,59,true,'day'], [23,0,false,'night']
];
for(const c of cases){
  fakeNow.h=c[0]; fakeNow.min=c[1];
  assert.strictEqual(fpoVisible(), c[2], `${c[0]}:${c[1]} 显示窗口错误`);
  assert.strictEqual(expectMode(), c[3], `${c[0]}:${c[1]} 档位错误`);
}
console.log('马棕油国内开盘前显示：6 个场景通过');
'''


@unittest.skipUnless(shutil.which('node'), '前端回归测试需要 Node.js')
class FrontendFcpoVisibilityTests(unittest.TestCase):
    def test_visible_in_m1130_and_day_windows(self):
        index = Path(__file__).with_name('index.html')
        result = subprocess.run(
            [shutil.which('node'), '-e', FCPO_VISIBILITY_HARNESS, str(index)],
            capture_output=True, text=True, encoding='utf-8', timeout=20,
        )
        self.assertEqual(result.returncode, 0,
                         msg=result.stdout + '\n' + result.stderr)
        self.assertIn('6 个场景通过', result.stdout)


POLLING_HARNESS = r'''
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const html = fs.readFileSync(process.argv[1], 'utf8');
function extract(startMarker, endMarker) {
  const start = html.indexOf(startMarker);
  const end = html.indexOf(endMarker, start);
  assert(start >= 0 && end > start, '无法提取前端函数: ' + startMarker);
  return html.slice(start, end);
}
vm.runInThisContext(
  extract('async function fetchTextWithTimeout(', 'function loadCache(){') + '\n' +
  extract('function loadCache(){', 'function saveCache(d){') + '\n' +
  extract('async function loadJson(){', '/* ---------- 腾讯行情') + '\n' +
  extract('async function refreshTx(){', '/* ---------- 调度') + '\n' +
  extract('async function mlFetch(', 'async function mlTick(){')
);
var UI_VER = '2.28', FETCH_TIMEOUT_MS = 25, DATA_CACHE_STALE_MS = 7200000;
var CACHE_KEY = 'test', TX_URL = 'https://unused/', ML_STALE_MIN = 5;
var jsonBusy = false, txBusy = false, txFail = 0;
var state = { data:null, tx:{}, sn:{}, snTime:'', snDate:'', txTime:'', txDate:'', txFail:0 };
var sessionStorage = { getItem:function(){ return null; }, setItem:function(){} };
var location = { pathname:'/futures-calc/', href:'' };
var document = { getElementById:function(){ return { textContent:'' }; } };
function saveCache(){}
function render(){}
function setLamp(){}
function collectCodes(){ return ['hf_CL']; }
var stored = null;
var localStorage = { getItem:function(){ return stored; }, setItem:function(){} };
function pad(n){ return String(n).padStart(2, '0'); }
function dataStamp(d){
  return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+' '+
         pad(d.getHours())+':'+pad(d.getMinutes());
}
function hangingFetch(_url, opts){
  return new Promise(function(_resolve, reject){
    opts.signal.addEventListener('abort', function(){ reject(new Error('aborted')); });
  });
}
(async function(){
  fetch = hangingFetch;
  assert.strictEqual(await loadJson(), false);
  assert.strictEqual(jsonBusy, false, 'data.json 超时后必须释放忙碌锁');

  const fresh = { ui:'2.28', generated_at:dataStamp(new Date()), rows:[{name:'x', code:'hf_CL'}] };
  fetch = async function(){ return { ok:true, text:async function(){ return JSON.stringify(fresh); } }; };
  assert.strictEqual(await loadJson(), true, '超时后的下一轮必须能重新进入');
  assert.strictEqual(state.data.generated_at, fresh.generated_at);

  const older = Object.assign({}, fresh, { generated_at:'2020-01-01 00:00' });
  fetch = async function(){ return { ok:true, text:async function(){ return JSON.stringify(older); } }; };
  assert.strictEqual(await loadJson(), false, '迟到的旧响应不得覆盖新基准');
  assert.strictEqual(state.data.generated_at, fresh.generated_at);

  fetch = hangingFetch;
  await refreshTx();
  assert.strictEqual(txBusy, false, '腾讯正文挂起超时后必须释放忙碌锁');

  state.data = null;
  stored = JSON.stringify({ ts:Date.now(), data:older });
  loadCache();
  assert.strictEqual(state.data, null, '缓存写入时间再新，也不能救活 24 小时以上的起始价');

  stored = JSON.stringify({ ts:Date.now(), data:fresh, sn:{hf_CL:{last:1}} });
  loadCache();
  assert(state.data && state.data.generated_at === fresh.generated_at, '新鲜起始价缓存仍可秒开');

  const oldDate = new Date(Date.now() - 3600000);
  jsonpMinline = async function(){ return { data:{result:{data:{minLine_1d:[1]}}} }; };
  buildPoints = function(){ return [{ date:dataStamp(oldDate).slice(0,10),
    min:oldDate.getHours()*60+oldDate.getMinutes(), price:89.42 }]; };
  hhmmOf = function(min){ return pad(Math.floor(min/60))+':'+pad(min%60); };
  const mq = await mlFetch('hf_FEF');
  assert(mq.ageMin >= 59, '分时年龄必须使用完整日期，跨午夜旧价不能变新价');
  assert.strictEqual(mlTag(mq), '分时 '+mq.t);
  mq.ageMin = 4; mq.ts = Date.now() - 120000;
  assert.strictEqual(mlTag(mq), '分时 '+mq.t, '驻留两分钟后年龄不能仍冻结在四分钟');
  console.log('前端轮询与缓存：8 个场景通过');
})().catch(function(e){ console.error(e && e.stack || e); process.exit(1); });
'''


@unittest.skipUnless(shutil.which('node'), '前端回归测试需要 Node.js')
class FrontendPollingTests(unittest.TestCase):
    def test_timeout_cache_regression_and_minline_age(self):
        index = Path(__file__).with_name('index.html')
        result = subprocess.run(
            [shutil.which('node'), '-e', POLLING_HARNESS, str(index)],
            capture_output=True, text=True, encoding='utf-8', timeout=20,
        )
        self.assertEqual(result.returncode, 0,
                         msg=result.stdout + '\n' + result.stderr)
        self.assertIn('8 个场景通过', result.stdout)


class NoContractTableTests(unittest.TestCase):
    """v1.27：无月份合约品种（现货）的守卫表本身。"""

    def test_spot_silver_is_registered_as_no_contract(self):
        self.assertTrue(fetch.ROLLOVER_NO_CONTRACT.get('伦敦银现货'))
        self.assertTrue(fetch.is_no_contract('伦敦银现货'))

    def test_dated_futures_are_not_no_contract(self):
        for name in ('美白银', '美黄金', 'WTI原油', '日橡胶', '新加坡铁矿石', '富时A50'):
            with self.subTest(name=name):
                self.assertFalse(fetch.is_no_contract(name))

    def test_unknown_name_is_not_no_contract(self):
        self.assertFalse(fetch.is_no_contract('不存在的品种'))
        self.assertFalse(fetch.is_no_contract(None))


class SpotSilverLegacyChannelTests(unittest.TestCase):
    """v1.27：完整重放 2026-12-04 13:30 伦敦银现货假换月事故。

    事故条件（全部实测）：新浪分时表比快照滞后 5~29 分钟 + 银价单边下跌
    → 快照最新价跌穿分时表区间 → 遗留通道1 rollover_suspect 误判换月
    → 起始价从 11:30 的 44.621 被改成昨结 45.90，涨跌幅 -1.93% → -4.66%。
    """

    FIXED_NOW = datetime(2026, 12, 4, 13, 30)
    TRUE_1130 = 44.621          # 11:30 真实成交价（分时表实测 + 12:52 轮双重确认）
    STALE_TAIL = 44.106         # 13:05 那根（表尾，滞后 25 分钟）
    LAST = 43.76                # 13:30 快照最新价
    PREV_SETTLE = 45.90         # 新浪 f[7] 昨结算

    def stale_bars(self):
        """表尾停在 13:05（滞后 25 分钟，仍在 max_age_min=30 内），lo/hi 覆盖不到 last。"""
        d = self.FIXED_NOW.date()
        return [
            (datetime(d.year, d.month, d.day, 7, 0), 45.903),
            (datetime(d.year, d.month, d.day, 11, 29), 44.591),
            (datetime(d.year, d.month, d.day, 11, 30), self.TRUE_1130),
            (datetime(d.year, d.month, d.day, 11, 31), 44.675),
            (datetime(d.year, d.month, d.day, 13, 5), self.STALE_TAIL),
        ]

    def test_channel1_would_misjudge_this_scenario(self):
        """先证明判据本身在事故条件下确实会误判 —— 否则守卫测的是不存在的东西。"""
        suspect, why = fetch.rollover_suspect(
            self.stale_bars(), self.LAST, self.FIXED_NOW)
        self.assertTrue(suspect, '事故条件应当能触发通道1（证明 bug 场景可复现）')
        self.assertIn('之外', why)

    def run_main(self):
        previous = {'contracts': {}, 'rows': []}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦敦银现货', 'M0230', None, 'hf_XAG')]), \
                    patch('fetch.now_cn', return_value=self.FIXED_NOW), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_XAG': quote(
                        self.LAST, prev_settle=self.PREV_SETTLE, volume=0,
                        time='13:30:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=self.stale_bars()), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(encoding='utf-8'))

    def test_spot_silver_keeps_true_1130_reference(self):
        """守卫生效：起始价保持 11:30 真实价，不被改成昨结。"""
        row = self.run_main()['rows'][0]
        self.assertAlmostEqual(row['close'], self.TRUE_1130, places=3)
        self.assertNotAlmostEqual(row['close'], self.PREV_SETTLE, places=2,
                                  msg='起始价绝不能被改成昨结')

    def test_spot_silver_is_never_marked_as_rollover(self):
        """守卫生效：不贴「换月」标、不写任何换月身份字段。"""
        row = self.run_main()['rows'][0]
        self.assertEqual(row['note'], '')
        self.assertEqual(row['ref'], '12-04 11:30')
        for key in ('roll', 'roll_src', 'roll_gap'):
            with self.subTest(key=key):
                self.assertNotIn(key, row)

    def test_spot_silver_pct_is_not_inflated(self):
        """涨跌幅必须是「11:30 → 现价」，不能是「昨结 → 现价」。"""
        row = self.run_main()['rows'][0]
        expected = (self.LAST - self.TRUE_1130) / self.TRUE_1130 * 100
        self.assertAlmostEqual(row['pct'], expected, places=4)
        self.assertGreater(row['pct'], -3.0,
                           '真实跌幅约 -1.93%；误报时会算成 -4.66%')


class SpotSilverInheritanceTests(unittest.TestCase):
    """v1.27：现货的误报「换月修正行」不得被继承到后续轮次/档位。"""

    def test_dirty_rollover_row_is_not_registered_in_prev_special(self):
        """上一版若含现货误报行，prev_special 不得登记它（切断跨档位传播）。"""
        dirty = {'name': '伦敦银现货', 'close': 45.9, 'last': 43.76,
                 'ref': '昨结', 'note': '换月', 'roll': 'fix'}
        previous = {'contracts': {}, 'rows': [dirty]}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            # 本轮取不到价（分时表空）→ 触发 v1.9.1 过渡继承路径
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦敦银现货', 'M0230', None, 'hf_XAG')]), \
                    patch('fetch.now_cn', return_value=datetime(2026, 12, 4, 15, 0)), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_XAG': quote(
                        43.90, prev_settle=45.90, volume=0,
                        time='15:00:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=[]), \
                    patch('fetch.sina_5day_minline', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            row = json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows'][0]
        # 不得把 11:30 档的昨结 45.9 继承成 15:00 档的起始价
        self.assertNotEqual(row.get('close'), 45.9)
        self.assertNotIn('roll', row)
        self.assertNotIn('note', row.get('note') and '换月' or 'x')


class CloseCaliberTableTests(unittest.TestCase):
    """v1.28：起始价来源口径表 —— 仅作口径元数据文档，不参与任何判定分支。

    曾考虑按口径让 v1.17 自检跳过非 intraday 品种，实测否决：
    铁矿有既有回归测试断言它必须参与自检（v1.25 修复本身即铁矿事件），
    日橡胶 day 档取当天日K收盘价本就落在区间内 —— 跳过只会丢掉保护。
    """

    def test_table_records_known_special_calibers(self):
        self.assertEqual(fetch.CLOSE_CALIBER.get('日橡胶'), 'dailyk_close')
        self.assertEqual(fetch.CLOSE_CALIBER.get('新加坡铁矿石'), 'dailyk_open')
        self.assertEqual(fetch.CLOSE_CALIBER.get('伦敦银现货'), 'spot')
        self.assertEqual(fetch.CLOSE_CALIBER.get('富时A50'), 'window')

    def test_unregistered_varieties_have_no_entry(self):
        for name in ('美白银', '美黄金', 'WTI原油', '美铜'):
            with self.subTest(name=name):
                self.assertNotIn(name, fetch.CLOSE_CALIBER)


class GuardCloseCaliberTests(unittest.TestCase):
    """v1.28：统一口径护栏（v1.23 美铜 -99% 事故的根治）。"""

    def test_normal_deviation_passes_through(self):
        v, ok = fetch.guard_close_caliber(100.0, 102.0)
        self.assertTrue(ok)
        self.assertEqual(v, 100.0)

    def test_boundary_25pct_passes(self):
        v, ok = fetch.guard_close_caliber(75.0, 100.0)
        self.assertTrue(ok, '恰好 25% 不应被拦')
        self.assertEqual(v, 75.0)

    def test_cent_to_dollar_is_recovered_by_div100(self):
        """美铜事故形态：618.873 美分未换算 vs 最新价 6.17 美元 → ÷100 还原。"""
        v, ok = fetch.guard_close_caliber(618.873, 6.17)
        self.assertTrue(ok, '应能 ÷100 还原，而不是直接拒绝')
        self.assertAlmostEqual(v, 6.18873, places=5)

    def test_dollar_to_cent_is_recovered_by_mul100(self):
        v, ok = fetch.guard_close_caliber(6.18873, 618.873)
        self.assertTrue(ok)
        self.assertAlmostEqual(v, 618.873, places=3)

    def test_unrecoverable_pollution_is_rejected(self):
        """既不能 ×100 也不能 ÷100 还原 → 必须拒绝，绝不写入。"""
        v, ok = fetch.guard_close_caliber(500.0, 100.0)
        self.assertFalse(ok, '无法还原的口径污染必须被拒')
        self.assertEqual(v, 500.0, '返回原值供调用方放弃')

    def test_missing_last_cannot_be_verified_so_passes(self):
        """两个快照源都失败时无从校验 → 放行（与 v1.16 现行行为一致）。"""
        self.assertEqual(fetch.guard_close_caliber(500.0, None), (500.0, True))
        self.assertEqual(fetch.guard_close_caliber(500.0, 0), (500.0, True))
        self.assertEqual(fetch.guard_close_caliber(500.0, -1), (500.0, True))

    def test_missing_close_passes(self):
        self.assertEqual(fetch.guard_close_caliber(None, 100.0), (None, True))

    def test_fallback_last_is_used_when_last_missing(self):
        """v1.31（D-11）：last 缺失时改用 fallback_last 校验，不得直接放行。

        原实现在两个快照源都失败时直接放行 —— 护栏恰好在最需要它的时候失效。
        """
        v, ok = fetch.guard_close_caliber(500.0, None, fallback_last=100.0)
        self.assertFalse(ok, 'last 缺失时应改用 fallback_last 校验并拒绝污染值')
        self.assertEqual(v, 500.0)

    def test_fallback_last_can_also_recover_units(self):
        v, ok = fetch.guard_close_caliber(618.873, None, fallback_last=6.17)
        self.assertTrue(ok)
        self.assertAlmostEqual(v, 6.18873, places=5)

    def test_fallback_last_within_range_passes(self):
        v, ok = fetch.guard_close_caliber(101.0, None, fallback_last=100.0)
        self.assertTrue(ok)
        self.assertEqual(v, 101.0)

    def test_both_last_and_fallback_missing_passes(self):
        """两者都缺才真正无从校验 → 保守放行。"""
        self.assertEqual(
            fetch.guard_close_caliber(500.0, None, fallback_last=None),
            (500.0, True))


class RefPointCoveredTests(unittest.TestCase):
    """v1.28（D-04 ②）：参考点覆盖校验 —— 纯函数，直接测。

    原实现只校验【最新一根】日K的年龄，从不校验参考点是否真被这 n 根覆盖。
    night_ref_point 可返回最多 20 天前的参考点 → 参考价必然落在最近 2 根日K
    区间之外 → 原实现无条件触发自检，把老时点的价"修正"成当前价。
    """

    FIRST = datetime(2026, 12, 3).date()
    LAST = datetime(2026, 12, 4).date()

    def test_reference_inside_range_is_covered(self):
        self.assertTrue(fetch.ref_point_covered(
            datetime(2026, 12, 4, 23, 0), self.FIRST, self.LAST))

    def test_reference_on_boundary_is_covered(self):
        self.assertTrue(fetch.ref_point_covered(
            datetime(2026, 12, 3, 0, 0), self.FIRST, self.LAST))
        self.assertTrue(fetch.ref_point_covered(
            datetime(2026, 12, 4, 23, 59), self.FIRST, self.LAST))

    def test_reference_older_than_range_is_not_covered(self):
        """20 天前的参考点 —— night_ref_point 的真实能力范围。"""
        self.assertFalse(fetch.ref_point_covered(
            datetime(2026, 11, 20, 23, 0), self.FIRST, self.LAST))

    def test_reference_newer_than_range_is_not_covered(self):
        self.assertFalse(fetch.ref_point_covered(
            datetime(2026, 12, 10, 23, 0), self.FIRST, self.LAST))

    def test_unparsable_reference_passes(self):
        """参考点无法解析时无从校验 → 放行（宁漏检不误伤）。"""
        self.assertTrue(fetch.ref_point_covered(None, self.FIRST, self.LAST))


class SelfCheckCoverageIntegrationTests(unittest.TestCase):
    """v1.28：护栏与锚定法在完整主流程中的行为。

    参考点覆盖校验本身由 RefPointCoveredTests 纯函数覆盖；此处只保留
    需要完整链路的护栏与真实换月用例。
    """

    def _run(self, name, sym, prev_contract, new_contract,
             prev_settle, last, month_range, ref_dt, bar_price=95.0):
        fixed_now = datetime(2026, 12, 4, 21, 17)
        # 主连分时：覆盖 ref_dt，确保起始价能取到 bar_price（超出月K区间）
        bars = [(ref_dt - timedelta(minutes=m), bar_price)
                for m in range(0, 240, 5)]
        previous = {
            'contracts': {sym: prev_contract},
            'rows': [{'name': name, 'close': bar_price, 'last': last,
                      'ref': f'{ref_dt:%m-%d %H:%M}',
                      'ref_actual': f'{ref_dt:%m-%d %H:%M}', 'gap_min': 0}],
        }
        # 主连有数据、月份合约为空 → 自检穿越必然失败 → 走退化昨结路径
        def minline(symbol):
            return bars if symbol == sym else []

        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [(name, 'M23', None, 'hf_' + sym)]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.night_ref_point', return_value=(ref_dt, 'night')), \
                    patch('fetch.sina_snapshot', return_value={'hf_' + sym: quote(
                        last, prev_settle=prev_settle, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={sym: {
                        'contract': new_contract, 'prev_settle': prev_settle,
                        'date': '2026-12-04'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', side_effect=minline), \
                    patch('fetch.month_kline_range', return_value=month_range), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(encoding='utf-8'))

    def test_anchor_rollover_still_fires(self):
        """锚定法判出的【真实换月】必须照常修正（铁矿 FEF2611→FEF2612）。"""
        data = self._run(
            '新加坡铁矿石', 'FEF', 'FEF2611', 'FEF2612',
            prev_settle=91.10, last=90.20,
            month_range=(88.0, 92.0,
                         datetime(2026, 12, 3).date(), datetime(2026, 12, 4).date()),
            ref_dt=datetime(2026, 12, 4, 23, 0))
        row = data['rows'][0]
        self.assertEqual(row['roll'], 'fix', '锚定法真实换月必须照常修正')
        self.assertEqual(row['note'], '换月')
        self.assertEqual(row['ref_contract'], 'FEF2612')

    def test_polluted_prev_settle_is_rejected_on_degraded_path(self):
        """退化昨结路径：昨结偏离最新价 >25% 且无法还原 → 不得写入。"""
        data = self._run(
            '新加坡铁矿石', 'FEF', 'FEF2611', 'FEF2612',
            prev_settle=5000.0, last=90.20,
            month_range=(88.0, 92.0,
                         datetime(2026, 12, 3).date(), datetime(2026, 12, 4).date()),
            ref_dt=datetime(2026, 12, 4, 23, 0))
        row = data['rows'][0]
        self.assertNotEqual(row['close'], 5000.0, '污染昨结绝不能写进起始价')
        self.assertLess(abs(row['close'] - row['last']) / row['last'], 0.25,
                        '写入值与最新价必须在同一量级（护栏生效）')
        self.assertNotIn('roll', row, '护栏拒绝后不得打换月标')


class RefSlotTests(unittest.TestCase):
    """v1.29（D-09）：档位提取 —— 区分同名同 code 的多档行。"""

    def test_parses_hour_minute(self):
        self.assertEqual(fetch._ref_slot('11-30 23:00'), '23:00')
        self.assertEqual(fetch._ref_slot('12-01 02:30'), '02:30')
        self.assertEqual(fetch._ref_slot('12-04 11:30'), '11:30')

    def test_unparsable_returns_none(self):
        for ref in ('昨结', '换月', None, '', '11-27美', '12-04 14:50收'):
            with self.subTest(ref=ref):
                self.assertIsNone(fetch._ref_slot(ref))

    def test_two_wti_slots_are_distinguishable(self):
        """原油两档同名同 code，只有档位不同 —— 这正是 D-09 的根因。"""
        self.assertNotEqual(fetch._ref_slot('11-30 23:00'),
                            fetch._ref_slot('12-01 02:30'))


class ZombieAnchorTests(unittest.TestCase):
    """v1.29（D-01）：僵尸锚 —— 长期未被 contracts_now 确认的锚必须剔除。

    根因：某 sym 锚定失败时不进 contracts_now，但 prev_contracts 里的旧值
    【永不剔除】，rollover_syms 又无年龄限制地拿它比对 —— 几个月前的死合约
    会被当成"前一任主力"，日后锚到新合约时凭空造一次换月修正。
    """

    def _run(self, previous, new_contract):
        fixed_now = datetime(2026, 12, 4, 21, 17)
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦铜', 'M01', None, 'hf_CAD')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_CAD': quote(
                        12158.85, prev_settle=12220.47, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={'CAD': {
                        'contract': new_contract, 'prev_settle': 12220.47,
                        'date': '2026-12-04'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(encoding='utf-8'))

    def _previous(self, seen_ts):
        prev = {'contracts': {'CAD': 'CAD2611'}, 'rows': []}
        if seen_ts is not None:
            prev['contracts_seen'] = {'CAD': seen_ts}
        return prev

    def test_long_unconfirmed_anchor_is_dropped(self):
        """33 天未确认的锚 = 僵尸 → 剔除，不得据它触发换月。"""
        data = self._run(self._previous('2026-11-01 10:00'), 'CAD2701')
        row = data['rows'][0]
        self.assertNotIn('roll', row, '僵尸锚必须被剔除，不得凭空造一次换月')
        # 僵尸锚 CAD2611 不得残留；本轮新锚 CAD2701 必须正常写盘
        self.assertNotEqual(data['contracts'].get('CAD'), 'CAD2611',
                            '僵尸锚不得再写盘')
        self.assertEqual(data['contracts'].get('CAD'), 'CAD2701')

    def test_recent_unconfirmed_anchor_is_kept(self):
        """1 天未确认的锚可能是刚换月 → 必须保留（不得漏检真实换月）。"""
        data = self._run(self._previous('2026-12-03 21:17'), 'CAD2701')
        row = data['rows'][0]
        self.assertEqual(row['roll'], 'fix', '近期锚必须保留，真实换月不能漏检')
        self.assertEqual(row['ref_contract'], 'CAD2701')

    def test_missing_seen_field_keeps_everything(self):
        """旧 data.json 无 contracts_seen → 无从判断 → 全部保留（渐进式部署）。"""
        data = self._run(self._previous(None), 'CAD2701')
        row = data['rows'][0]
        self.assertEqual(row['roll'], 'fix', '首轮无时间戳时行为必须与修复前一致')

    def test_seen_field_is_written_for_confirmed_anchors(self):
        """本轮确认的锚必须写入时间戳，否则下一轮无从判断僵尸。"""
        data = self._run(self._previous(None), 'CAD2701')
        self.assertIn('CAD', data['contracts_seen'])
        self.assertEqual(data['contracts_seen']['CAD'], '2026-12-04 21:17')


class LegacyChannelDedupTests(unittest.TestCase):
    """v1.29（D-05）：去重必须跑在遗留通道【之后】。

    原位置在 v1.16 段之后、遗留通道之前，而遗留通道才设置 roll='fix' ——
    锚定失败的品种（原油两档同 code 同 last）会产出两条数值全等的行，
    去重已经跑完、拦不住。
    """

    def test_legacy_channel_duplicates_are_removed(self):
        fixed_now = datetime(2026, 12, 4, 23, 10)
        # 锚定失败 → 两行都走遗留通道；bars 与 last 完全相同 → 修正后数值全等
        stale_bars = [(fixed_now.replace(hour=22, minute=m), 83.0 + m * 0.01)
                      for m in range(0, 50, 5)]
        previous = {'contracts': {}, 'rows': []}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [
                        ('WTI原油(23:00)', 'M23', '102.CL00Y', 'hf_CL'),
                        ('WTI原油(02:30)', 'M0230', '102.CL00Y', 'hf_CL'),
                    ]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_CL': quote(
                        82.0, prev_settle=84.36, volume=1234,
                        time='23:10:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=stale_bars), \
                    patch('fetch.time.sleep'):
                fetch.main()
            rows = json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows']
        fixed = [r for r in rows if r.get('roll') == 'fix']
        if len(fixed) >= 2:
            keys = {(r['code'], r['close'], r['last'], r['chg']) for r in fixed}
            self.assertEqual(len(keys), len(fixed),
                             '遗留通道产出的数值全等重复行必须被去重')
        self.assertLessEqual(len(rows), 2, '不得因去重顺序问题多出重复行')


class SamePriceTests(unittest.TestCase):
    """v1.30（D-06）：同值不误标 —— v1.25 的修复原本只在 v1.17 自检路径里。"""

    def test_identical_prices(self):
        self.assertTrue(fetch.is_same_price(89.42, 89.42))

    def test_float_noise_is_still_same(self):
        self.assertTrue(fetch.is_same_price(89.42, 89.4200000001))

    def test_different_prices(self):
        self.assertFalse(fetch.is_same_price(89.42, 89.10))

    def test_none_is_never_same(self):
        """None 无法判定"相同" —— 必须返回 False，否则会误跳过修正。"""
        self.assertFalse(fetch.is_same_price(None, 89.42))
        self.assertFalse(fetch.is_same_price(89.42, None))
        self.assertFalse(fetch.is_same_price(None, None))


class CrossGapTests(unittest.TestCase):
    """v1.30（D-07）：穿越取价笔必须真落在原参考时点附近。

    原实现 allow_stale=True 完全绕过 gap 检查 —— 新合约分时表只有一根几天前的
    bar 也能产出"穿越"价，ref 保持标称时点而 ref_actual/gap_min 暴露真实偏移。
    """

    def test_nearby_hit_is_accepted(self):
        ref = datetime(2026, 12, 4, 23, 0)
        self.assertFalse(fetch.cross_gap_too_far(ref, datetime(2026, 12, 4, 22, 58)))

    def test_far_hit_is_rejected(self):
        ref = datetime(2026, 12, 4, 23, 0)
        self.assertTrue(fetch.cross_gap_too_far(ref, datetime(2026, 12, 1, 23, 0)))

    def test_boundary_is_accepted(self):
        ref = datetime(2026, 12, 4, 23, 0)
        hit = ref - timedelta(hours=fetch.CROSS_MAX_GAP_HOURS)
        self.assertFalse(fetch.cross_gap_too_far(ref, hit))

    def test_missing_timestamps_cannot_be_judged(self):
        """无法判定时放行（与既有"宁漏检不误伤"取向一致）。"""
        self.assertFalse(fetch.cross_gap_too_far(None, datetime(2026, 12, 4, 23, 0)))
        self.assertFalse(fetch.cross_gap_too_far(datetime(2026, 12, 4, 23, 0), None))


class SuspectRolloverTests(unittest.TestCase):
    """v1.30（D-08）：确认换月但无昨结可退时，不得静默丢弃。"""

    def test_no_prev_settle_marks_suspect_instead_of_silent_skip(self):
        fixed_now = datetime(2026, 12, 4, 21, 17)
        previous = {'contracts': {'CAD': 'CAD2611'}, 'rows': [],
                    'contracts_seen': {'CAD': '2026-12-04 20:00'}}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦铜', 'M01', None, 'hf_CAD')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_CAD': quote(
                        12158.85, prev_settle=None, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={'CAD': {
                        'contract': 'CAD2701', 'prev_settle': None,
                        'date': '2026-12-04'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            row = json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows'][0]
        self.assertEqual(row.get('roll'), 'suspect',
                         '无昨结时必须留痕，不得静默跳过')
        self.assertEqual(row.get('note'), '换月未修正')

    def test_suspect_row_is_not_registered_as_fix_for_inheritance(self):
        """suspect 行 note 含「换月」子串，但绝不能被当成修正行继承。"""
        suspect = {'name': '伦铜', 'close': 12220.47, 'last': 12158.85,
                   'ref': '12-04 01:00', 'note': '换月未修正', 'roll': 'suspect'}
        fixed = {'name': '伦铜', 'close': 12100.00, 'last': 12158.85,
                 'ref': '12-04 01:00', 'note': '换月', 'roll': 'fix'}
        previous = {'contracts': {}, 'rows': [suspect, fixed],
                    'contracts_seen': {}}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦铜', 'M01', None, 'hf_CAD')]), \
                    patch('fetch.now_cn', return_value=datetime(2026, 12, 4, 21, 17)), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_CAD': quote(
                        12158.85, prev_settle=12220.47, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            row = json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows'][0]
        self.assertNotEqual(row.get('close'), 12220.47,
                            'suspect 行的失真起始价不得被继承')
        self.assertNotEqual(row.get('roll'), 'suspect')


class RefContractGateTests(unittest.TestCase):
    """v1.31（D-13）：ref_contract 必须与 ref_prev 同门槛（无昨结不写）。"""

    def _run(self, prev_settle):
        fixed_now = datetime(2026, 12, 4, 21, 17)
        previous = {'contracts': {'CAD': 'CAD2611'}, 'rows': [],
                    'contracts_seen': {'CAD': '2026-12-04 20:00'}}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦铜', 'M01', None, 'hf_CAD')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.sina_snapshot', return_value={'hf_CAD': quote(
                        12158.85, prev_settle=prev_settle, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={'CAD': {
                        'contract': 'CAD2611', 'prev_settle': prev_settle,
                        'date': '2026-12-04'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=[]), \
                    patch('fetch.time.sleep'):
                fetch.main()
            return json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows'][0]

    def test_no_prev_settle_writes_no_ref_contract(self):
        """L2 回滚后旧锚 prev_settle=None → 不得声称锚合约口径。"""
        row = self._run(None)
        self.assertNotIn('ref_contract', row,
                         '无昨结时不得写 ref_contract（否则前端可能亮永久「切月中」）')
        self.assertNotIn('ref_prev', row)

    def test_with_prev_settle_writes_ref_contract(self):
        row = self._run(12220.47)
        self.assertEqual(row.get('ref_contract'), 'CAD2611')
        self.assertAlmostEqual(row.get('ref_prev'), 12220.47, places=2)


class FutureRefPointTests(unittest.TestCase):
    """v1.31（D-12）：参考点落在未来时必须拒绝穿越。

    ref_price_from_bars 遇到第一根 dt > now 就 break，best 退化成【表末根】
    = 当前价 → 穿越静默变成"close := 当前价"，给出 pct≈0 的假结果。
    """

    def test_future_reference_point_does_not_degenerate_to_current_price(self):
        fixed_now = datetime(2026, 12, 4, 21, 17)
        future_ref = datetime(2026, 12, 5, 23, 0)          # 明天 23:00
        bars = [(fixed_now.replace(hour=20, minute=m), 12200.0 + m)
                for m in range(0, 60, 5)]
        previous = {'contracts': {'CAD': 'CAD2611'}, 'rows': [],
                    'contracts_seen': {'CAD': '2026-12-04 20:00'}}
        with tempfile.TemporaryDirectory() as td:
            fake_file = str(Path(td) / 'fetch.py')
            (Path(td) / 'data.json').write_text(
                json.dumps(previous, ensure_ascii=False), encoding='utf-8')
            with patch('fetch.__file__', fake_file), \
                    patch('fetch.VARIETIES', [('伦铜', 'M01', None, 'hf_CAD')]), \
                    patch('fetch.now_cn', return_value=fixed_now), \
                    patch('fetch.get_night_calendar',
                          return_value=({'2026-12-04'}, {'2026-12-03'})), \
                    patch('fetch.night_ref_point', return_value=(future_ref, 'night')), \
                    patch('fetch.sina_snapshot', return_value={'hf_CAD': quote(
                        12158.85, prev_settle=12220.47, volume=1234,
                        time='21:17:00', date='2026-12-04')}), \
                    patch('fetch.sina_active_contracts', return_value={'CAD': {
                        'contract': 'CAD2701', 'prev_settle': 12220.47,
                        'date': '2026-12-04'}}), \
                    patch('fetch.em_snapshot', return_value={}), \
                    patch('fetch.sina_minline_today', return_value=bars), \
                    patch('fetch.time.sleep'):
                fetch.main()
            row = json.loads((Path(td) / 'data.json').read_text(
                encoding='utf-8'))['rows'][0]
        # 不得把 close 写成"当前价"（那会给出 pct≈0 的假结果）
        self.assertNotAlmostEqual(row['close'], row['last'], places=2,
                                  msg='未来参考点不得退化成取表末根（=当前价）')
        self.assertNotAlmostEqual(row['pct'] or 0, 0.0, places=2,
                                  msg='不得给出 pct≈0 的假结果')


if __name__ == '__main__':
    unittest.main()
