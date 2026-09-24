"""Real multiwindow heads-up disappears while its status icon remains visible."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.translate.prepare import TranslatePreparer, main
from scripts.translate.fixture import FixtureError

FIXTURES=Path(__file__).parent/'fixtures'
BANNER=(FIXTURES/'round2-system-gms-heads-up.xml').read_text()
CLEAR=(FIXTURES/'round2-system-status-icon-only.xml').read_text()


class HeadsUpMatcherTests(unittest.TestCase):
    def test_real_heads_up_without_toast_is_still_blocking(self):
        self.assertTrue(TranslatePreparer.visible_gms_heads_up(BANNER))
        self.assertFalse(any(n.get('class')=='android.widget.Toast' for n in ET.fromstring(BANNER).iter()))

    def test_real_persistent_status_icon_never_blocks(self):
        self.assertIn('Translate notification: Update Google Play services',CLEAR)
        self.assertFalse(TranslatePreparer.visible_gms_heads_up(CLEAR))

    def test_hidden_wrong_package_or_unrelated_notification_does_not_match(self):
        for change in ('hidden','package','title','body'):
            tree=ET.fromstring(BANNER)
            row=next(n for n in tree.iter() if n.get('resource-id')=='com.android.systemui:id/expandableNotificationRow')
            if change=='hidden':row.set('displayed','false')
            elif change=='package':row.set('package','example.other')
            else:
                target='android:id/title' if change=='title' else 'android:id/text'
                next(n for n in row.iter() if n.get('resource-id')==target).set('text','Other notification')
            self.assertFalse(TranslatePreparer.visible_gms_heads_up(ET.tostring(tree,encoding='unicode')),change)

    def test_missing_or_invalid_visible_banner_bounds_fail_closed(self):
        for bounds in ('','[0,0][0,100]','nonsense'):
            tree=ET.fromstring(BANNER)
            next(n for n in tree.iter() if n.get('resource-id')=='com.android.systemui:id/expandableNotificationRow').set('bounds',bounds)
            with self.assertRaisesRegex(FixtureError,'bounds_unusable'):
                TranslatePreparer.visible_gms_heads_up(ET.tostring(tree,encoding='unicode'))


class PreparationCaptureTests(unittest.TestCase):
    def capture(self,frames,*,task=2108,budget=100,failure=False):
        clock=[0.0];saved=[];report={};device=Mock()
        def capture(path,*,deadline):
            clock[0]+=.1
            saved.append((path,deadline))
            return {'xml':frames[min(len(saved)-1,len(frames)-1)],'directory':str(path)}
        device.capture.side_effect=capture
        with tempfile.TemporaryDirectory() as directory, \
             patch('scripts.translate.prepare.time.monotonic',side_effect=lambda:clock[0]), \
             patch('scripts.translate.prepare.time.sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            worker=TranslatePreparer(device,task,directory,report,timeout=budget)
            if failure:
                with self.assertRaisesRegex(FixtureError,'gms_heads_up'):worker.capture('baseline_home')
                value=None
            else:value=worker.capture('baseline_home')
        device.execute_control.assert_not_called()
        return value,saved,report,clock[0]

    def test_new_tasks_preserve_every_blocked_frame_before_returning_clear_page(self):
        for task in (2108,2109):
            value,saved,report,_=self.capture([BANNER,BANNER,CLEAR],task=task)
            self.assertEqual(value['xml'],CLEAR);self.assertEqual(len(saved),3)
            self.assertEqual(len(report['captures']),3)
            wait=report['system_overlay_waits'][0]
            self.assertEqual(wait['status'],'cleared');self.assertEqual(len(wait['blocked_captures']),2)
            self.assertEqual(wait['actions'],0)
            self.assertEqual({deadline for _,deadline in saved},{20})

    def test_total_deadline_bounds_wait_and_keeps_failed_scene_evidence(self):
        _,saved,report,elapsed=self.capture([BANNER],budget=1,failure=True)
        self.assertEqual({deadline for _,deadline in saved},{1})
        self.assertLessEqual(elapsed,1.1)
        self.assertEqual(report['system_overlay_waits'][0]['status'],'timeout')
        self.assertEqual(len(report['captures']),len(saved))

    def test_status_icon_only_causes_one_capture_and_no_wait(self):
        _,saved,report,_=self.capture([CLEAR])
        self.assertEqual(len(saved),1);self.assertNotIn('system_overlay_waits',report)

    def test_legacy_tasks_keep_original_single_capture_even_with_banner(self):
        for task in (2100,2101):
            value,saved,report,_=self.capture([BANNER],task=task)
            self.assertEqual(value['xml'],BANNER);self.assertEqual(len(saved),1)
            self.assertEqual(saved[0][1],100);self.assertNotIn('system_overlay_waits',report)

    def test_prepare_constructor_enables_all_windows_only_for_new_tasks(self):
        for task in (2100,2101,2108,2109):
            with tempfile.TemporaryDirectory() as directory, \
                 patch('scripts.translate.prepare.AppiumDevice') as device, \
                 patch('scripts.translate.prepare.TranslatePreparer') as worker:
                worker.return_value.deadline=123
                device.return_value.preflight.return_value={}
                target=Path(directory)/'output'
                self.assertEqual(main(['--task-id',str(task),'--manifest',str(Path(directory)/'manifest.json'),
                                      '--output-dir',str(target),'--device','emulator-5558']),0)
                self.assertEqual(device.call_args.kwargs.get('include_system_windows',False),task in (2108,2109))
                device.return_value.close.assert_called_once()


if __name__=='__main__':unittest.main()
