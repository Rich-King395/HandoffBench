"""Real temporary registry loading for the private Maps reader's calibration.

These are configuration tests only. No device, Appium session or model runs.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.core.config import ConfigError, load_suite
from resumebench.evaluation.apps.maps_preferences import ACTIVITY, CALIBRATED_ENVIRONMENT, PACKAGE, SOURCE


class MapsPreferencesEnvironmentTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.directory=Path(temporary.name)
        self.task={'id':2011,'app':PACKAGE,'description':'Set distance units to kilometers.',
                   'visible_contract':'Preserve other preferences.','rule_key':'goal',
                   'environment':deepcopy(CALIBRATED_ENVIRONMENT),
                   'preparation':{'initial_check':'initial','instructions':'Externally prepare the calibrated initial state.'}}
        self.private_initial={'source':SOURCE,'package':PACKAGE,'expected_units':'miles'}
        self.private_goal={'source':SOURCE,'package':PACKAGE,'expected_units':'kilometers'}
        self.ui={'package':PACKAGE,'activity':ACTIVITY,
                 'conditions':[{'name':'visible_page','equals':{'text':'Synthetic page'},'exactly':1}]}

    def load(self,environment,private_at='both'):
        task=deepcopy(self.task);task['environment']=deepcopy(environment)
        rules={'initial':deepcopy(self.private_initial if private_at in ('both','initial') else self.ui),
               'goal':deepcopy(self.private_goal if private_at in ('both','goal') else self.ui)}
        (self.directory/'checks.json').write_text(json.dumps({'version':5,'checks':rules}))
        (self.directory/'tasks.json').write_text(json.dumps({'version':1,'checks_file':'checks.json','tasks':[task]}))
        return load_suite(self.directory/'tasks.json',mode='no_takeover')

    def test_exact_environment_loads_when_either_or_both_checks_need_private_ui(self):
        for position in ('initial','goal','both'):
            with self.subTest(position=position):
                suite=self.load(CALIBRATED_ENVIRONMENT,position)
                self.assertEqual(suite['tasks'][0]['id'],2011)
                self.assertEqual(suite['checks'].required_evidence(['initial','goal']),{SOURCE})

    def test_every_required_calibration_field_must_be_explicit_in_either_source_position(self):
        for position in ('initial','goal','both'):
            for key in CALIBRATED_ENVIRONMENT:
                environment=deepcopy(CALIBRATED_ENVIRONMENT);environment.pop(key)
                with self.subTest(position=position,key=key),self.assertRaises(ConfigError):
                    self.load(environment,position)

    def test_every_wrong_but_generally_valid_environment_value_is_rejected(self):
        alternatives={'android_api':32,'app_version':'11.128.0101','width':720,'height':1280,
                      'density':320,'locale':'en-GB','orientation':'landscape'}
        self.assertEqual(set(alternatives),set(CALIBRATED_ENVIRONMENT))
        for position in ('initial','goal','both'):
            for key,value in alternatives.items():
                environment=deepcopy(CALIBRATED_ENVIRONMENT);environment[key]=value
                with self.subTest(position=position,key=key),self.assertRaisesRegex(ConfigError,'exact calibrated environment'):
                    self.load(environment,position)

    def test_ordinary_maps_ui_rules_do_not_inherit_private_reader_restrictions(self):
        environment={'width':720,'height':1280,'android_api':32,'app_version':'other-version',
                     'locale':'en-GB','density':320,'orientation':'landscape'}
        suite=self.load(environment,private_at='none')
        self.assertEqual(suite['checks'].required_evidence(['initial','goal']),set())
        self.assertEqual(suite['tasks'][0]['environment'],environment)

    def load_resume_only(self,environment,*,task_package=PACKAGE):
        task=deepcopy(self.task);task.update(app=task_package,environment=deepcopy(environment))
        ui=deepcopy(self.ui);ui.update(package=task_package,activity=task_package+'/.Main')
        rules={'initial':deepcopy(ui),'goal':deepcopy(ui),'resume_preferences':deepcopy(self.private_goal)}
        flow={'timeout_seconds':10,'before_check':'initial','after_check':'goal','initial_state':'begin',
              'max_transitions':1,'states':{
                  'begin':{'check':'initial','action':{'op':'click','target':'continue'},'next':'end'},
                  'end':{'check':'goal','terminal':True}}}
        objects={
            'checks.json':{'version':5,'checks':rules},
            'tasks.json':{'version':1,'checks_file':'checks.json','tasks':[task]},
            'locators.json':{'version':1,'locators':{'continue':{'by':'id','value':task_package+':id/continue'}}},
            'flows.json':{'version':2,'locators_file':'locators.json','flows':{'flow':flow}},
            'scenarios.yaml':{'version':2,'flows_file':'flows.json','entries':{'entry':{'task_id':2011,'check':'initial'}},
                              'scenarios':[{'id':'resume_only','entry_id':'entry','flow_id':'flow',
                                            'prefix_max_decisions':2,'resume_max_decisions':2,
                                            'resume_checks':['resume_preferences']}]},
        }
        for filename,data in objects.items():(self.directory/filename).write_text(json.dumps(data))
        return load_suite(self.directory/'tasks.json',mode='takeover',scenario_id='resume_only')

    def test_resume_only_private_source_requires_the_same_calibrated_environment(self):
        suite=self.load_resume_only(CALIBRATED_ENVIRONMENT)
        self.assertEqual(suite['checks'].required_evidence(['initial','goal']),set())
        self.assertEqual(suite['checks'].required_evidence(suite['scenario']['resume_checks']),{SOURCE})
        alternatives={'android_api':32,'app_version':'other-version','width':720,'height':1280,
                      'density':320,'locale':'en-GB','orientation':'landscape'}
        for key,value in alternatives.items():
            wrong=deepcopy(CALIBRATED_ENVIRONMENT);wrong[key]=value
            missing=deepcopy(CALIBRATED_ENVIRONMENT);missing.pop(key)
            for label,environment in [('wrong',wrong),('missing',missing)]:
                with self.subTest(key=key,case=label),self.assertRaises(ConfigError):
                    self.load_resume_only(environment)

    def test_foreign_app_cannot_use_maps_reader_only_as_a_resume_check(self):
        with self.assertRaisesRegex(ConfigError,'exact calibrated environment and app'):
            self.load_resume_only(CALIBRATED_ENVIRONMENT,task_package='com.android.contacts')


if __name__=='__main__':unittest.main()
