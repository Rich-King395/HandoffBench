"""Public online labels vary in counts while their object prefix remains fixed."""
import unittest
from resumebench.agents.reference import matching_nodes, validate_selector


class OnlineReferenceSelectors(unittest.TestCase):
    def test_explicit_layout_union_preserves_common_identity_and_uniqueness(self):
        selector = {'equals': {'text': 'Green'}, 'any_of': [
            {'equals': {'text': 'Green'}, 'ancestor': {'equals': {'class': 'List'}}},
            {'equals': {'text': 'Green'}, 'ancestor': {'equals': {'resource-id': 'search'},
               'not_descendant': {'equals': {'class': 'List'}}}}]}
        direct = '<hierarchy><node resource-id="search"><node text="Green"/></node></hierarchy>'
        alias = '<hierarchy><node resource-id="search"><node class="List"><node text="Green"/></node><node text="Green"/></node></hierarchy>'
        for xml in (direct, alias):
            self.assertEqual(len(matching_nodes(xml, selector)), 1)
        self.assertEqual(len(matching_nodes(direct.replace('Green', 'Black'), selector)), 0)
        duplicated = alias.replace('<node class="List"><node text="Green"/>',
                                   '<node class="List"><node text="Green"/><node text="Green"/>')
        self.assertEqual(len(matching_nodes(duplicated, selector)), 2)
        # A union tests each node once; overlap cannot manufacture duplicate matches.
        overlap = {'equals': {'text': 'Green'}, 'any_of': [
            {'equals': {'text': 'Green'}}, {'equals': {'text': 'Green'}}]}
        self.assertEqual(len(matching_nodes(direct, overlap)), 1)

    def test_layout_union_is_nonempty_typed_and_depth_bounded(self):
        for variants in ([], {}, 'anything', [None], [{'equals': {}}],
                         [{'equals': {'text': 'Green'}}] * 9):
            with self.subTest(variants=variants), self.assertRaises(ValueError):
                validate_selector({'equals': {'text': 'Green'}, 'any_of': variants})
        spec = {'equals': {'text': 'Green'}}
        for _ in range(5):
            spec = {'equals': {'text': 'Green'}, 'any_of': [spec]}
        with self.assertRaises(ValueError):
            validate_selector(spec)

    def test_prefix_retains_exact_attributes_and_object_identity(self):
        xml = '<hierarchy><node package="youtube" clickable="true" content-desc="Target - Blender - 24 million views"/><node package="youtube" clickable="true" content-desc="Other - Blender - 24 million views"/><node package="other" clickable="true" content-desc="Target - Blender - 24 million views"/></hierarchy>'
        selector = {"equals": {"package": "youtube", "clickable": "true"},
                    "prefixes": {"content-desc": "Target - Blender - "}}
        self.assertEqual(len(matching_nodes(xml, selector)), 1)
        self.assertEqual(len(matching_nodes(xml.replace('24 million', '25 million'), selector)), 1)
        self.assertEqual(len(matching_nodes(xml.replace('Target - Blender', 'Target - Impostor'), selector)), 0)

    def test_empty_or_untyped_prefix_cannot_broaden_selector(self):
        for prefixes in ({}, [], {"text": ""}, {"text": None}, {"": "foo"}):
            with self.subTest(prefixes=prefixes), self.assertRaises(ValueError):
                validate_selector({"equals": {"package": "youtube"}, "prefixes": prefixes})
        with self.assertRaises(ValueError):
            validate_selector({"prefixes": {"text": "foo"}})

    def test_prefix_is_supported_in_descendant_with_existing_equals_semantics(self):
        xml = '<hierarchy><node text="card"><node content-desc="Title dynamic"/></node><node text="card"><node content-desc="Wrong"/></node></hierarchy>'
        spec = {"equals": {"text": "card"}, "descendant": {"equals": {"content-desc": "Title dynamic"}, "prefixes": {"content-desc": "Title "}}}
        self.assertEqual(len(matching_nodes(xml, spec)), 1)
        self.assertEqual(len(matching_nodes(xml, {"equals": {"text": "card"}})), 2)
