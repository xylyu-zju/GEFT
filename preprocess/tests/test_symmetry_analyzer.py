import unittest
from src.analyzers.symmetry_analyzer import SymmetryAnalyzer

class TestSymmetryAnalyzer(unittest.TestCase):

    def setUp(self):
        self.analyzer = SymmetryAnalyzer()

    def test_analyze_final_pairs_with_multiple_mosfets(self):
        # 模拟输入数据
        all_paths = [
            {'net': 'net1_D', 'start': 'VDD', 'path_prefix': ('NM1', 'NM2'), 'pair': 'NM1, NM2'},
            {'net': 'net1_G', 'start': 'VDD', 'path_prefix': ('NM1', 'NM2'), 'pair': 'NM1, NM3'},
            {'net': 'net1_S', 'start': 'VDD', 'path_prefix': ('NM1', 'NM2'), 'pair': 'NM2, NM3'},
            {'net': 'net2_D', 'start': 'VDD', 'path_prefix': ('NM4', 'NM5'), 'pair': 'NM4, NM5'},
            {'net': 'net2_G', 'start': 'VDD', 'path_prefix': ('NM4', 'NM5'), 'pair': 'NM4, NM6'},
            {'net': 'net2_S', 'start': 'VDD', 'path_prefix': ('NM4', 'NM5'), 'pair': 'NM5, NM6'},
        ]

        # 执行分析
        analyzed_paths = self.analyzer.analyze_final_pairs(all_paths)

        # 验证结果
        self.assertIn('final_pair', analyzed_paths[0]['D'])
        self.assertIn('final_pair', analyzed_paths[1]['D'])
        self.assertEqual(analyzed_paths[0]['D']['final_pair'], 'NM1, NM2; NM2, NM3')
        self.assertEqual(analyzed_paths[1]['D']['final_pair'], 'NM4, NM5')

if __name__ == '__main__':
    unittest.main()