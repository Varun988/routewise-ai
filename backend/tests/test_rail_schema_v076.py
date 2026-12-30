import io
import unittest
from contextlib import redirect_stdout
from routewise.providers.rail_schema import schema_paths, print_schema


class RailSchemaTests(unittest.TestCase):
    def test_nested_shape_without_values(self):
        secret = 'SENSITIVE_VALUE_123'
        result = schema_paths({'data': [{'name': secret, 'price': 123, 'ok': True}]})
        self.assertIn(('$.data', 'array'), result)
        self.assertIn(('$.data[*].name', 'string'), result)
        self.assertIn(('$.data[*].price', 'number'), result)
        self.assertNotIn(secret, repr(result))
        self.assertNotIn('123', repr(result))

    def test_bad_keys_redacted(self):
        result = schema_paths({'secret@example.com': 'private'})
        self.assertEqual(result[1], ('$.<redacted-key>', 'null'))

    def test_bounded(self):
        result = schema_paths({'items': [{'x': 1, 'y': 2}]}, max_paths=2)
        self.assertEqual(len(result), 2)

    def test_print_no_values(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            print_schema({'status': 'CONFIDENTIAL'})
        self.assertIn('$.status string', stream.getvalue())
        self.assertNotIn('CONFIDENTIAL', stream.getvalue())

    def test_invalid_limits(self):
        for kwargs in ({'max_paths': 0}, {'max_depth': -1}, {'max_paths': True}):
            with self.assertRaises(ValueError):
                schema_paths({}, **kwargs)
