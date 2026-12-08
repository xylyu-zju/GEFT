import unittest
from src.models.transistor_node import TransistorNode

class TestTransistorNode(unittest.TestCase):

    def test_is_transistor_node(self):
        self.assertTrue(TransistorNode.is_transistor_node("NM1"))
        self.assertTrue(TransistorNode.is_transistor_node("PM2"))
        self.assertFalse(TransistorNode.is_transistor_node("R1"))
        self.assertFalse(TransistorNode.is_transistor_node("VDD"))

    def test_strip_digits(self):
        self.assertEqual(TransistorNode.strip_digits("NM1"), "NM")
        self.assertEqual(TransistorNode.strip_digits("PM2"), "PM")
        self.assertEqual(TransistorNode.strip_digits("R1"), "R")
        self.assertEqual(TransistorNode.strip_digits("VDD"), "VDD")

    def test_extract_info(self):
        self.assertEqual(TransistorNode.extract_info("NM1_D"), ("NM", "1", "D"))
        self.assertEqual(TransistorNode.extract_info("PM2_S"), ("PM", "2", "S"))
        self.assertEqual(TransistorNode.extract_info("NM3"), ("NM", "3", ""))
        self.assertEqual(TransistorNode.extract_info("R1"), (None, None, None))

    def test_extract_prefix(self):
        self.assertEqual(TransistorNode.extract_prefix("NM1_D"), "NM1")
        self.assertEqual(TransistorNode.extract_prefix("PM2_S"), "PM2")
        self.assertEqual(TransistorNode.extract_prefix("NM3"), "NM3")
        self.assertEqual(TransistorNode.extract_prefix("R1"), None)

if __name__ == '__main__':
    unittest.main()