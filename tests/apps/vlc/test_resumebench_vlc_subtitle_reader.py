"""Narrow host-copy subtitle evidence contract; no device or model calls."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

from resumebench.evaluation.apps import vlc_subtitle_reader as reader
from resumebench.evaluation.apps.vlc_evidence import VlcEvidenceError, VlcReadError, parse_media_session
from scripts.vlc.prepare_subtitles import VlcSubtitlePreparer, subtitle_ui_rules, immersive_hint
from scripts.vlc.prepare import PreparationError
from resumebench.evaluation.checks import Checker


class SubtitleCopyTest(unittest.TestCase):
    def database(self, path, *, version=37, rows=(), identity='99ed2fc1b6b4295f5682e10256cc01db'):
        with sqlite3.connect(path) as db:
            db.execute(f'PRAGMA user_version={version}')
            db.execute('CREATE TABLE room_master_table(identity_hash TEXT)')
            db.execute('INSERT INTO room_master_table VALUES (?)',(identity,))
            db.execute('CREATE TABLE SLAVES_table(slave_media_mrl TEXT, slave_type INTEGER, slave_priority INTEGER, slave_uri TEXT)')
            db.executemany('INSERT INTO SLAVES_table VALUES (?,?,?,?)',rows)

    def read(self, path):
        data=Path(path).read_bytes()
        class FakeReader:
            deadline=time.monotonic()+20
            def _run(self, args, **kwargs):
                assert args[-1]==reader.DATABASE
                return data
        with tempfile.TemporaryDirectory() as directory:
            return reader.read_copy(FakeReader(),directory,{'db':{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()},'wal':None})

    def test_fixed_copy_reads_only_owned_video_rows(self):
        goal=(reader.PREFIX+'rb2030_lesson.mp4',0,2,reader.PREFIX+'rb2030_english.srt')
        foreign=('file:///outside/video.mp4',0,2,'file:///outside/subtitle.srt')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'source.db';self.database(path,rows=[foreign,goal]);before=path.read_bytes()
            self.assertEqual(self.read(path),[dict(zip(reader.COLUMNS,goal))]);self.assertEqual(path.read_bytes(),before)

    def test_unknown_schema_rejected(self):
        for options in ({'version':38},{'identity':'wrong'}):
            with self.subTest(options=options),tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/'source.db';self.database(path,**options)
                with self.assertRaisesRegex(VlcReadError,'unsupported_vlc_subtitle_schema'):self.read(path)

    def test_duplicate_and_malformed_bindings_rejected(self):
        row=dict(zip(reader.COLUMNS,(reader.PREFIX+'rb2030_lesson.mp4',0,2,reader.PREFIX+'rb2030_english.srt')))
        for values in ([row,row],[{**row,'slave_type':False}],[{**row,'slave_uri':'https://outside/sub.srt'}],[{**row,'slave_media_mrl':'file:///outside/video.mp4'}]):
            with self.subTest(values=values),self.assertRaises(VlcEvidenceError):reader.validate_bindings(values)

    def test_preparer_rejects_local_reset_before_device_access(self):
        for state,kwargs in [('clean',{}),('baseline',{'reset_owned_files':True}),('baseline',{'fixture_manifest':'old.json'})]:
            worker=VlcSubtitlePreparer(object(),2030,'unused',{})
            with self.subTest(state=state,kwargs=kwargs),self.assertRaisesRegex(PreparationError,'whole_emulator_restore'):worker.run(state,**kwargs)

    def test_calibrated_rules_are_valid(self):
        self.assertIn('folder',Checker({'version':8,'checks':subtitle_ui_rules()}).names)

    def test_actual_android_hint_is_scoped_to_vlc_video_activity(self):
        folder=Path(__file__).with_name('fixtures')/'subtitles'
        page={'xml':(folder/'immersive_hint.xml').read_text(),
              'activity':json.loads((folder/'PROVENANCE.json').read_text())['captures']['immersive_hint']['activity']}
        self.assertTrue(immersive_hint(page))
        self.assertFalse(immersive_hint({**page,'activity':['unrelated/activity']}))
        self.assertFalse(immersive_hint({**page,'xml':page['xml'].replace('Got it','Unrelated action')}))


if __name__=='__main__':unittest.main()
