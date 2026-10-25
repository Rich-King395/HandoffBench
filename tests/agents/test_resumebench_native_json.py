"""Characterize shared JSON hooks while retaining each native parser's rules."""
import math
import unittest

from resumebench.agents import gui_owl, phonebuddy


class NativeJSONTests(unittest.TestCase):
    def parse(self, provider, body):
        prefix = "Action: Inspect.\n" if provider is gui_owl else ""
        return provider.parse_tool_call(prefix + "<tool_call>" + body + "</tool_call>")[0]

    def test_duplicate_keys_and_constants_keep_error_precedence(self):
        cases = [
            ('{"name":"mobile_use","name":"mobile_use","arguments":{}}', "duplicate keys"),
            ('{"name":"mobile_use","arguments":{"x":1,"\\u0078":2}}', "duplicate keys"),
            ('{"name":"mobile_use","arguments":{"x":NaN}}', "a nonfinite number"),
            ('{"name":"mobile_use","arguments":{"x":Infinity}}', "a nonfinite number"),
            ('{"name":"mobile_use","arguments":{"x":-Infinity}}', "a nonfinite number"),
            ('{"name":"mobile_use","name":"mobile_use","arguments":{"x":NaN}}',
             "a nonfinite number"),
            ('{"name":"mobile_use","arguments":{"x":1,"x":2,"y":NaN}}',
             "a nonfinite number"),
            ('{"name":"mobile_use","arguments":{"x":1,"x":2},"y":NaN}', "duplicate keys"),
        ]
        for provider in (phonebuddy, gui_owl):
            for body, error in cases:
                with self.subTest(provider=provider.__name__, body=body):
                    with self.assertRaises(ValueError) as caught:
                        self.parse(provider, body)
                    self.assertIs(type(caught.exception), ValueError)
                    self.assertEqual(str(caught.exception), "Tool-call JSON contains " + error)
                    self.assertIsNone(caught.exception.__cause__)

    def test_floats_keep_precision_signed_zero_and_provider_overflow_rules(self):
        for provider in (phonebuddy, gui_owl):
            call = self.parse(provider, '{"name":"mobile_use","arguments":{"x":0.29,"y":-0.0}}')
            self.assertEqual(call["arguments"]["x"].hex(), (0.29).hex())
            self.assertEqual(call["arguments"]["y"].hex(), (-0.0).hex())
        body = '{"name":"mobile_use","arguments":{"x":1e999}}'
        self.assertTrue(math.isinf(self.parse(phonebuddy, body)["arguments"]["x"]))
        with self.assertRaisesRegex(ValueError, "Tool-call JSON contains a nonfinite number"):
            self.parse(gui_owl, body)

    def test_phonebuddy_xml_numeric_parameters_keep_json_validation(self):
        for value, error in (('{"x":1,"x":2}', "duplicate keys"), ("NaN", "a nonfinite number")):
            body = '<function=click><parameter=points>' + value + '</parameter></function>'
            with self.subTest(value=value), self.assertRaises(ValueError) as caught:
                self.parse(phonebuddy, body)
            self.assertEqual(str(caught.exception), "Tool-call JSON contains " + error)
