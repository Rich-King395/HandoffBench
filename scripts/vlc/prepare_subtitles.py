"""Owned local-video preparation; subtitle sessions reset by whole-AVD restore."""
from copy import deepcopy
from pathlib import Path
import tempfile
import time
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import vlc_evidence as vlc
from scripts.vlc.fixture import prepare_media_files, write_json
from scripts.vlc.prepare import VlcPreparer, PreparationError, PREFIX, MAIN, condition, rule, selector

VIDEO = vlc.PACKAGE + '/org.videolan.vlc.gui.video.VideoPlayerActivity'
BROWSER = vlc.PACKAGE + '/org.videolan.vlc.gui.SecondaryActivity'


def subtitle_ui_rules():
    root = [condition('player', 'player_root'), condition('no_tips', 'close', count=0),
            condition('no_immersive_prompt', **{'resource-id':'android:id/ok'}, count=0)]
    rules = {
        'home': rule([condition('browse_navigation', 'nav_directories'), condition('audio_navigation', 'nav_audio')]),
        'browse': rule([condition('internal_memory', 'title', text='Internal memory'),
                        condition('browse_navigation', 'nav_directories', selected='true')]),
        'internal': rule([condition('breadcrumb', **{'content-desc':'Folder: Internal memory'}),
                          condition('owned_parent', 'title', text='ResumeBench')], activity=BROWSER),
        'owned_parent': rule([condition('breadcrumb', **{'content-desc':'Folder: ResumeBench'}),
                              condition('owned_root', 'title', text='2030')], activity=BROWSER),
        'folder': rule([condition('owned_breadcrumb', **{'content-desc':'Folder: 2030'}),
                        *[condition(name, 'title', text=name) for name in vlc.FILE_SPECS[2030]],
                        condition('exact_files', 'title', count=4)], activity=BROWSER),
        'tips': rule([condition('tips_title','title',text='Video player tips'), condition('tips_close','close')], activity=VIDEO),
        'hidden': rule([*root,condition('hidden_controls','player_overlay_play',count=0)], activity=VIDEO),
        'empty_tracks': rule([condition('subtitles','track_title',text='Subtitles', **{'content-desc':'Subtitle tracks'}),
                              condition('empty','empty_view',text='No track'),
                              condition('no_track_list','track_list',count=0)], activity=VIDEO),
    }
    for name in ('lesson','preview'):
        for mode, description in (('playing','Pause'),('paused','Play')):
            rules[f'{name}_{mode}'] = rule([*root,condition('right_video','player_overlay_title',text='rb2030_'+name),
                condition('playback_state','player_overlay_play',**{'content-desc':description}),condition('tracks','player_overlay_tracks')], activity=VIDEO)
    return rules


def immersive_hint(page):
    """Android's system hint overlays VLC while VLC retains the activity."""
    if page.get('activity') != [VIDEO]:
        return False
    nodes=list(ET.fromstring(page['xml']).iter('node'))
    def exact(resource,text):
        return [node for node in nodes if node.get('package')=='android'
                and node.get('resource-id')==resource and node.get('text')==text
                and node.get('displayed','true')=='true' and node.get('enabled')=='true']
    return len(exact('android:id/immersive_cling_title','Viewing full screen'))==1 and len(exact('android:id/ok','Got it'))==1


class VlcSubtitlePreparer(VlcPreparer):
    def __init__(self, device, task_id, directory, report, *, checker=None, timeout=600):
        if type(task_id) is not int or task_id != 2030:
            raise PreparationError('unsupported_vlc_subtitle_task')
        self.device,self.task_id,self.directory,self.report=device,task_id,Path(directory),report
        self.deadline,self.official_checker=time.monotonic()+timeout,checker
        report.update(actions=[],captures=[],checks=[],evidence=[])
        self.checker=Checker({'version':8,'checks':subtitle_ui_rules()})

    def folder(self):
        self.click(selector('nav_directories'),before='home',after='browse')
        self.click(selector('title','Internal memory'),before='browse',after='internal')
        self.click(selector('title','ResumeBench'),before='internal',after='owned_parent')
        return self.click(selector('title','2030'),before='owned_parent',after='folder')

    def open_paused(self, name='lesson'):
        self.click(selector('title',f'rb2030_{name}.mp4'),before='folder',after=None)
        # VLC's tutorial and Android's first immersive hint may arrive together.
        # Both are external preparation, never Agent decisions or hidden replay.
        time.sleep(2)
        dismissed=set();shown=False;end=min(self.deadline,time.monotonic()+45)
        while time.monotonic()<end:
            page=self.capture('opening-'+name)
            if immersive_hint(page):
                if 'immersive' in dismissed: raise PreparationError('immersive_hint_reappeared')
                self.report['checks'].append({'name':'android_immersive_hint','result':{'status':'true'}})
                self.control({'op':'click','target':{'by':'id','value':'android:id/ok'}});dismissed.add('immersive')
            elif self.check('tips',page):
                if 'tips' in dismissed: raise PreparationError('video_tips_reappeared')
                self.click(selector('close'),before='tips',after=None);dismissed.add('tips')
            elif self.check(name+'_paused',page):return page
            elif self.check(name+'_playing',page):
                return self.click(selector('player_overlay_play'),before=name+'_playing',after=name+'_paused')
            elif self.check('hidden',page) and not shown:
                self.click(selector('player_root'),before='hidden',after=None);shown=True
            time.sleep(.2)
        raise PreparationError('video_controls_did_not_settle')

    def library_before(self):
        reader=vlc.VlcReader(self.device.adb_path,self.device.serial,'/sdcard/ResumeBench/2030',deadline=self.deadline,report={'operations':[]})
        end=min(self.deadline,time.monotonic()+30)
        while time.monotonic()<end:
            before=reader.database_fingerprint()
            with tempfile.TemporaryDirectory(prefix='vlc-subtitle-preparation-') as path:
                reader.copy_database(path,before)
                tables=vlc._read_database(Path(path)/'vlc_media.db',deadline=self.deadline)
            if before==reader.database_fingerprint() and vlc._owned_media(tables,2030) is not None:return tables
            time.sleep(.25)
        raise PreparationError('video_library_not_stably_indexed')

    def run(self,state,*,reset_owned_files=False,fixture_manifest=None,calibration_media_manifest=None):
        if state not in {'baseline','entry'} or reset_owned_files or fixture_manifest or calibration_media_manifest:
            raise PreparationError('subtitle_task_requires_fresh_whole_emulator_restore_before_each_trial')
        manifest_path=self.directory/'vlc-ownership.json'
        files=prepare_media_files(self.device.adb_path,self.device.serial,self.directory/'media',task_id=2030,deadline=self.deadline)
        self.report.update(media=files,fixture_manifest=str(manifest_path.resolve()),restoration='whole_emulator_snapshot_only')
        self.restart();self.folder();original=self.library_before()
        manifest={'version':1,'owner':'resumebench-vlc-subtitles','task_id':2030,'serial':self.device.serial,
                  'package':vlc.PACKAGE,'stage':'preparing','media_manifest':files['manifest_path'],'original_tables':deepcopy(original)}
        write_json(manifest_path,manifest,exclusive=True)
        self.open_paused()
        self.click(selector('player_overlay_tracks'),before='lesson_paused',after='empty_tracks')
        self.control({'op':'back'},before='empty_tracks',after='hidden')
        self.control({'op':'back'},before='hidden',after='folder')
        page=self.wait('folder');snapshot=self.read('subtitle-baseline')
        self.private_check('initial',snapshot,page)
        if (vlc._protected_playlists(snapshot['tables'],all_playlists=True)!=vlc._protected_playlists(original,all_playlists=True)
                or vlc._owned_media(snapshot['tables'],2030)!=vlc._owned_media(original,2030)):
            raise PreparationError('video_preparation_changed_protected_library')
        manifest.update(stage='applied',baseline_snapshot=deepcopy(snapshot));write_json(manifest_path,manifest)
        if state=='entry':
            page=self.open_paused();snapshot=self.read('subtitle-entry');self.private_check('initial',snapshot,page)
        self.official_page(state,page,snapshot)
        return snapshot
