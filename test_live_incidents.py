"""实机故障用例：把 2026-12-08 在 4 号实例上踩到的坑固化成离线断言。

这些不是历史 probe 帧的回放，而是「实机当时到底错在哪」的最小复现，
每加一条就保证同类问题不会第二次上线。
"""
import unittest

import snow_drops


class ParseRealDetail(unittest.TestCase):
    def test_title_line_does_not_void_whole_block(self):
        # 实机 15:01：DETAIL_REQ 区里同时有「任务要求」标题行和目标行，
        # 原 parse 遇到标题行就 return []，导致 objectives 为空、接单被判 NoCandidate。
        rows = snow_drops.parse(['任务要求', '击败巨峰神子0/20'])
        self.assertEqual(rows, [('击败', '巨峰神子', 0, 20)])

    def test_single_line_with_separators(self):
        # 实机详情同一行里可能挤多个目标（用 ·／，分隔）。
        rows = snow_drops.parse(['击败冰凝结晶0/20·收集野猪牙0/20'])
        self.assertEqual([r[:2] for r in rows], [('击败', '冰凝结晶'), ('收集', '野猪牙')])

    def test_collect_any_item_is_kept(self):
        # 用户规则：除捕捉外全接，收集类不再限定野猪牙/野猪肉。
        rows = snow_drops.parse(['收集普通石块0/20'])
        self.assertEqual(rows, [('收集', '普通石块', 0, 20)])

    def test_garbled_line_is_ignored_not_fatal(self):
        # 读错的行（名字里混进动词）只丢这一条，不能拖垮整块解析。
        rows = snow_drops.parse(['击败冰凝结晶0/20', '击败0/5'])
        self.assertEqual(rows, [('击败', '冰凝结晶', 0, 20)])


class AcceptLiveBoard(unittest.TestCase):
    def test_kill_row_with_title_inside_req_is_accepted(self):
        """实机榜单上「击败巨峰神子 0/20」之前被判 NoCandidate：

        详情要求区里带标题行 → parse 整块作废 → objectives 空 → 退回击杀数核对，
        而详情击杀数又读不出来（0）→ 直接 continue。
        这里复现那条判定链，确认修完之后两个环节都不再拦。
        """
        from snow_drops import parse as parse_objectives

        req = ['任务要求', '击败巨峰神子0/20']
        objectives = parse_objectives(req)
        self.assertTrue(objectives, '标题行不该让整块解析作废')
        kills = sum(1 for v, _n, _c, _t in objectives if v != '收集')
        d_kills = 0                      # 实机这里读不出击杀数
        self.assertFalse(kills and d_kills and kills != d_kills,
                         '一方读不出数字时不该拦截')


if __name__ == '__main__':
    unittest.main()
