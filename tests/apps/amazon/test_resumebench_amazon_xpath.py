"""Compile and evaluate the real native XPath against recorded XML, offline.

Uses Java 11+'s standard XPath engine when Java is installed; no new Python
dependency, Appium session, Android operation or model call is involved.
"""
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import re
import xml.etree.ElementTree as ET

import yaml

from tests.paths import PROJECT_ROOT


JAVA = '''import java.nio.file.*;
import javax.xml.xpath.*;
import javax.xml.parsers.*;
import org.w3c.dom.*;
class CheckXPath {
  public static void main(String[] args) throws Exception {
    // The maintained union has two complete identity clauses. Keep a finite
    // compile limit sized for it; XML external entities remain disabled.
    System.setProperty("jdk.xml.xpathExprOpLimit", "500");
    XPathExpression expression = XPathFactory.newInstance().newXPath().compile(Files.readString(Path.of(args[0])));
    DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
    factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
    for (int i=1; i<args.length; i++) {
      Document doc = factory.newDocumentBuilder().parse(args[i]);
      System.out.println(((NodeList)expression.evaluate(doc, XPathConstants.NODESET)).getLength());
    }
  }
}'''


@unittest.skipUnless(shutil.which('java'), 'Java 11+ is needed for offline native XPath compilation')
class AmazonNativeXPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        (self.directory / 'CheckXPath.java').write_text(JAVA)
        self.selector = yaml.safe_load((PROJECT_ROOT / 'resumebench/configs/locators.yaml').read_text())['locators']['amazon_2059_green_result']['value']

    def fixture(self, name):
        return ET.parse(PROJECT_ROOT / f'tests/apps/amazon/fixtures/{name}.xml').getroot()

    def evaluate(self, roots, selector=None):
        path = self.directory / 'selector.txt'
        path.write_text(self.selector if selector is None else selector)
        inputs = []
        for index, original in enumerate(roots):
            root = deepcopy(original)
            for node in root.iter():
                if node.tag == 'node':
                    # Inner Java classes contain '$', which is not legal in
                    # an XML tag. These unqueried classes remain generic nodes.
                    name = node.get('class', '')
                    node.tag = name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*', name) else 'node'
            target = self.directory / f'{index}.xml'
            ET.ElementTree(root).write(target, encoding='utf-8', xml_declaration=True)
            inputs.append(str(target))
        return subprocess.run([shutil.which('java'), str(self.directory / 'CheckXPath.java'),
                               str(path), *inputs], capture_output=True, text=True, timeout=30)

    def test_recorded_list_alias_and_direct_layout_all_match_one_target(self):
        roots = [self.fixture(n) for n in ('amazon-taja-short-query-results',
                 'amazon-taja-list-card-alias', 'amazon-taja-direct-cards')]
        result = self.evaluate(roots)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), ['1', '1', '1'])

    def test_two_real_product_cards_remain_two_matches(self):
        root = self.fixture('amazon-taja-list-card-alias')
        search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
        listing = next(n for n in search if n.get('class') == 'android.widget.ListView' and n.get('text') == '')
        card = next(n for n in listing if any(c.get('content-desc', '').startswith('Green, Journals') for c in n.iter('node')))
        second = deepcopy(card)
        second.set('resource-id', 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee')
        listing.append(second)
        result = self.evaluate([root])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '2')

    def test_outside_alias_cannot_replace_wrong_actual_product(self):
        root = self.fixture('amazon-taja-list-card-alias')
        search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
        listing = next(n for n in search if n.get('class') == 'android.widget.ListView' and n.get('text') == '')
        for node in listing.iter('node'):
            if node.get('content-desc') == 'Taja':
                node.set('content-desc', 'Different brand')
        result = self.evaluate([root])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '0')

    def test_missing_empty_literal_quote_is_a_real_syntax_error(self):
        malformed = self.selector.replace("[@text='']", "[@text=']", 1)
        self.assertNotEqual(malformed, self.selector)
        result = self.evaluate([self.fixture('amazon-taja-list-card-alias')], malformed)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('XPathExpressionException', result.stderr)
