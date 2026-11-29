"""Generated coverage for metadata parser and validation regressions."""

from itertools import product
import json
from pathlib import Path
from random import Random
import tempfile
import unittest
from unittest.mock import patch

from cli_support import invoke
from metadata_defaults import EXPECTED_DOC_TYPES, MEMORY_FILES, default_body, expected_metadata
from metadata_frontmatter import parse_frontmatter, render_frontmatter
import metadata_repair
from metadata_validation import validate_metadata


UNSUPPORTED_SCALARS = (
    "{key: value}", "[one, two]", "key: value", "&anchor value", "*anchor",
    "!tag value", "|", ">", "]", "}", ",word", "- nested", "? key", "key:\tvalue",
)
MALFORMED_QUOTES = ('"unterminated', "'unterminated", '"quoted" junk', "'quoted'#adjacent")


def envelop(block, body=""):
    return f"---\n{block}---\n{body}"


class ParserProperties(unittest.TestCase):
    def test_frontmatter_envelope_preserves_every_character_after_delimiter(self):
        # 76005a2 and e39561e distinguished absent and unterminated headers.
        for prefix, opening, closing, body in product(
            ("", "\n", "\n\n"), ("", " ", "\t"), ("", "\t", "  "),
            ("", "# Header", "\n# Header\n", "---\nNested delimiter\n", "\r\n\u2028😀"),
        ):
            with self.subTest(prefix=prefix, opening=opening, closing=closing, body=body):
                header = f"{prefix}---{opening}\nkey: a:b\n"
                self.assertEqual(
                    parse_frontmatter(f"{header}---{closing}\n{body}"),
                    ({"key": "a:b"}, body, True),
                )
                with self.assertRaisesRegex(ValueError, "^Unterminated YAML frontmatter"):
                    parse_frontmatter(header + "ordinary Markdown\n")
                near_miss = f"{prefix} ---{opening}\nkey: a:b\n---\n{body}"
                self.assertEqual(parse_frontmatter(near_miss), ({}, near_miss, False))

    def test_list_acceptance_depends_on_key_state_and_consistent_indent(self):
        # 76005a2 rejected orphan items, mixed indent and lists under scalars.
        # 4589fed made a comment-only value empty and rejected empty list items.
        for indent, second_indent, header in product(
            (" ", "  ", "\t", " \t"), (" ", "  ", "\t", " \t"),
            ("", "tags:\n", "tags: # comment\n", "tags: scalar\n", 'tags: ""\n'),
        ):
            first_item = f"{indent}- one # ignored\n"
            second_item = f"{second_indent}- two\n"
            block = header + first_item + "  # comment between items\n" + second_item
            with self.subTest(indent=indent, second_indent=second_indent, header=header):
                if header in ("tags:\n", "tags: # comment\n") and indent == second_indent:
                    self.assertEqual(parse_frontmatter(envelop(block))[0], {"tags": ["one", "two"]})
                else:
                    with self.assertRaises(ValueError):
                        parse_frontmatter(envelop(block))
                with self.assertRaisesRegex(ValueError, "^Unsupported empty YAML list item"):
                    parse_frontmatter(envelop(f"tags:\n{indent}- # comment only\n"))

    def test_mapping_separation_and_uniqueness_are_independent_of_key_spelling(self):
        # b254432 required whitespace between a mapping colon and a value.
        # 76005a2 rejected duplicate keys, regardless of surrounding comments.
        literals = (("val", "val"), ("a:b", "a:b"), ("https://example.test:80/a:b", "https://example.test:80/a:b"),
                    ("key#12", "key#12"), ('"Roadmap"', "Roadmap"), ("#comment", None))
        for key, before_colon, separator, (raw, literal) in product(
            ("title", "custom-2", "_extra", "界"), ("", " ", "\t"),
            (" ", "\t", " \t"), literals,
        ):
            with self.subTest(key=key, before_colon=before_colon, separator=separator, raw=raw):
                mapping_key = f"{key}{before_colon}:"
                line = f"{mapping_key}{separator}{raw}\n"
                self.assertEqual(parse_frontmatter(envelop(line))[0], {key: literal})
                with self.assertRaisesRegex(ValueError, "^Unsupported YAML syntax"):
                    parse_frontmatter(envelop(f"{mapping_key}{raw}\n"))
                with self.assertRaisesRegex(ValueError, "^Duplicate YAML key"):
                    parse_frontmatter(envelop(f"{line}# comment\n{key}: other\n"))
        self.assertEqual(parse_frontmatter(envelop("empty:\nspaces:  \n"))[0],
                         {"empty": None, "spaces": None})

    def test_scalar_and_list_comments_leave_literal_quotes_and_hashes(self):
        # 4589fed applied scalar grammar to both fields and list items.
        values = {
            """It's a "fine" day""": """It's a "fine" day""",
            "issue#123": "issue#123",
            "'It''s # literal'": "It's # literal",
            '"A \\"quote\\" # literal"': 'A "quote" # literal',
            '"Back\\\\slash and line\\nnext"': "Back\\slash and line\nnext",
            "\u00a0literal\u00a0# hash\u00a0": "\u00a0literal\u00a0# hash\u00a0",
            **{json.dumps(value): value for value in UNSUPPORTED_SCALARS},
        }
        for (raw, expected), comment in product(values.items(), ("", " # comment", "\t# comment")):
            with self.subTest(raw=raw, comment=comment):
                parsed = parse_frontmatter(envelop(f"key: {raw}{comment}\nitems:\n  - {raw}{comment}\n"))[0]
                self.assertEqual(parsed, {"key": expected, "items": [expected]})

    def test_render_parse_roundtrip_on_supported_unicode_and_constructs(self):
        # 94f4a8b and 4589fed made rendered scalars safe to parse without coercion.
        rng = Random(458908)
        scalars = [
            "", "null", "yes", "TRUE", "off", "~", "1", ".5", "2026-11-29",
            "foo # bar", "a: b", "a:", "It's a \"fine\" day", " .nan", "😀", "[😀]",
            '[markup]', '{literal}', '"literal"', "'literal'", "C:\\temp\\path",
            "\u00a0literal\u00a0# hash\u00a0", " leading ", "line\nbreak",
        ]
        codepoints = [
            *range(0xA0), 0x2028, 0x2029, 0xFFFE, 0xFFFF, 0x10000, 0x10FFFF,
            *(rng.randrange(0x110000) for _ in range(512)),
        ]
        for codepoint in codepoints:
            if not 0xD800 <= codepoint <= 0xDFFF:
                char = chr(codepoint)
                scalars.extend((char, f"before{char}after"))
        for value in scalars:
            with self.subTest(value=repr(value)):
                metadata = {"title": value, "tags": [value, ""], "custom": None}
                rendered = render_frontmatter(metadata)
                self.assertEqual(parse_frontmatter(envelop(rendered, "# Body\n")), (metadata, "# Body\n", True))
                self.assertEqual(render_frontmatter(parse_frontmatter(envelop(rendered))[0]), rendered)

    def test_yaml_type_spellings_and_punctuation_are_quoted_in_fields_and_lists(self):
        # 4589fed kept values as strings under YAML 1.1 and 1.2 resolvers.
        words = ("null", "true", "false", "yes", "no", "on", "off", "y", "n", ".inf", ".nan")
        ambiguous = {"~", "2026-11-29", "2026-11-29T12:00:00Z", "key:\tvalue", "literal\t# hash"}
        for word in words:
            ambiguous.update((word.lower(), word.upper(), word.title()))
        for digit in range(10):
            ambiguous.update(str(digit) + suffix for suffix in ("", ".1", "e4", ":20"))
            ambiguous.update(prefix + str(digit) for prefix in ("+", "-", ".", "0x", "0o", "0b"))
        for value in sorted(ambiguous):
            with self.subTest(value=value):
                rendered = render_frontmatter({"key": value, "items": [value]})
                self.assertEqual(rendered.splitlines(), [
                    f"key: {json.dumps(value)}", "items:", f"  - {json.dumps(value)}",
                ])

        for codepoint in (0x85, 0x9F, 0x2028, 0x2029, 0xFFFE, 0xFFFF, 0x1F600):
            char = chr(codepoint)
            encoded = char if codepoint > 0xFFFF else f"\\u{codepoint:04x}"
            data = {"key": f"[{char}]", "items": [f"[{char}]"]}
            with self.subTest(codepoint=codepoint):
                self.assertEqual(render_frontmatter(data),
                                 f'key: "[{encoded}]"\nitems:\n  - "[{encoded}]"\n')

    def test_escaped_surrogate_pairs_decode_and_isolated_code_units_fail(self):
        for high, low in product((0xD800, 0xD812, 0xDBFF), (0xDC00, 0xDC12, 0xDFFF)):
            pair = f"\\u{high:04x}\\u{low:04x}"
            codepoint = 0x10000 + (high - 0xD800) * 1024 + low - 0xDC00
            with self.subTest(high=high, low=low):
                self.assertEqual(
                    parse_frontmatter(envelop(f'key: "{pair}"\n'))[0],
                    {"key": chr(codepoint)},
                )
                for isolated in (high, low):
                    with self.assertRaisesRegex(ValueError, "^Unsupported unpaired Unicode surrogate"):
                        parse_frontmatter(envelop(f'key: "\\u{isolated:04x}"\n'))

    def test_february_boundary_follows_the_gregorian_cycle(self):
        # e39561e validated real calendar dates beyond the YYYY-MM-DD shape.
        for year in range(2000, 2400):
            leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
            for field, day in product(("created", "updated"), (28, 29, 30)):
                value = f"{year}-02-{day}"
                with self.subTest(field=field, value=value):
                    metadata = expected_metadata("TASKS.md")
                    metadata[field] = value
                    expected = [] if day == 28 or (leap and day == 29) else [
                        f"Invalid date format for {field}: {value}",
                    ]
                    self.assertEqual(validate_metadata(metadata, "TASKS.md"), expected)

    def test_canonical_defaults_are_valid_independent_objects(self):
        for filename in MEMORY_FILES:
            with self.subTest(filename=filename):
                template = expected_metadata(filename)
                self.assertEqual(validate_metadata(template, filename), [])
                self.assertEqual(template["doc_type"], EXPECTED_DOC_TYPES[filename])
                self.assertTrue(default_body(filename).startswith(f"# {template['title']}\n"))
                self.assertEqual(template["related"], [other for other in MEMORY_FILES if other != filename])
                for field in ("tags", "audience", "related"):
                    template[field].append("mutation")
                    self.assertNotIn("mutation", expected_metadata(filename)[field])
                for other_filename in MEMORY_FILES:
                    if other_filename != filename:
                        errors = validate_metadata(expected_metadata(filename), other_filename)
                        self.assertEqual(len(errors), 1)
                        self.assertIn(f"Invalid doc_type for {other_filename}", errors[0])

    def test_repair_rejects_generated_mismatches_before_returning_output(self):
        for generated in ("title: wrong\n", "title: [unsupported]\n", "tags:\n"):
            with self.subTest(generated=generated), patch.object(
                metadata_repair, "render_frontmatter", return_value=generated,
            ), self.assertRaises(ValueError):
                metadata_repair.ensure_frontmatter("# Body\n", "TASKS.md")

    def test_invalid_frontmatter_fails_both_clis_without_rewriting_input(self):
        invalid = [
            "custom:Roadmap\n", 'custom: "\\ud800"\n', 'custom: "\\udfff"\n',
            *(block for value in (*UNSUPPORTED_SCALARS, *MALFORMED_QUOTES)
              for block in (f"custom: {value}\n", f"custom:\n  - {value}\n")),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repair = ("repair_metadata.py", "--root", root)
            validate = ("validate_metadata.py", "--root", root)
            self.assertEqual(invoke(*repair).returncode, 0)
            path = root / "docs" / "TASKS.md"
            template = path.read_bytes()
            for block in invalid:
                with self.subTest(block=block):
                    original = template.replace(b"---\n\n", block.encode() + b"---\n\n", 1)
                    path.write_bytes(original)
                    self.assertEqual(invoke(*validate).returncode, 1)
                    self.assertEqual(invoke(*repair, "--touch").returncode, 1)
                    self.assertEqual(path.read_bytes(), original)

    def test_repair_touch_preserves_valid_values_and_body_then_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repair = ("repair_metadata.py", "--root", root)
            validate = ("validate_metadata.py", "--root", root)
            self.assertEqual(invoke(*repair).returncode, 0)
            path = root / "docs" / "TASKS.md"
            template, body, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            template["updated"] = "2020-01-01"
            block = (
                "custom: 'It''s [fine] # literal' # comment\n"
                'fallback: "true" # comment\nextras: # comment\n'
                '  - "123" # comment\n  - value#hash # comment\n'
            )
            template["title"] = "[Roadmap]"
            initial = envelop(render_frontmatter(template) + block, body)
            path.write_text(initial, encoding="utf-8")
            self.assertEqual(invoke(*validate).returncode, 0)
            self.assertEqual(invoke(*repair, "--touch").returncode, 0)
            after = path.read_text(encoding="utf-8")
            self.assertEqual(invoke(*validate).returncode, 0)
            data, parsed_body, _ = parse_frontmatter(after)
            self.assertEqual(parsed_body, body)
            self.assertEqual(data["title"], "[Roadmap]")
            self.assertEqual(data["custom"], "It's [fine] # literal")
            self.assertEqual(data["fallback"], "true")
            self.assertEqual(data["extras"], ["123", "value#hash"])
            self.assertIn('fallback: "true"', after)
            self.assertIn('  - "123"', after)
            self.assertEqual(invoke(*repair, "--touch").returncode, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), after)
