"""New image/version bindings; no Docker daemon, database or network."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import ast
from types import SimpleNamespace
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
SCRIPT=HERE/'morhon-odoo19.sh'
OLD_IMAGE='registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo:19-20261126-mail78-dac2bdf716eb@sha256:b7b1135980d6629e4f5bb9578c318df55ec682b8884c1688aa37f6bd6816fce7'
NEW_IMAGE='registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261231-direct-fdbb85bc0d57@sha256:d3f27561975a5d2d20f6e7cf84c3c36b6543534e65d415a88b3041f1220ce7b5'


class VersionSync(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='morhon810-pins-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'instance'

    def prepare(self):
        x=subprocess.run(['bash',str(SCRIPT),'prepare','--root',str(self.root)],capture_output=True,text=True)
        self.assertEqual(x.returncode,0,x.stderr)
        return json.loads((self.root/'installation.json').read_text())

    def test_new_regular_pin_matches_compose_metadata(self):
        meta=self.prepare()
        cfg=json.loads((self.root/'compose.json').read_text())
        self.assertEqual(meta['installer_version'],'8.19')
        self.assertEqual(meta['image'],NEW_IMAGE)
        self.assertEqual(cfg['services']['web']['image'],NEW_IMAGE)
        self.assertFalse(meta['demo'])

    def reject_old(self,version,image=OLD_IMAGE):
        meta=self.prepare()
        # Both actual old public versions used this same fixed image. No
        # deliberate rewrite to the new image may create a false positive.
        meta.update(installer_version=version,image=image)
        (self.root/'installation.json').write_text(json.dumps(meta))
        before={str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*') if p.is_file()}
        x=subprocess.run(['bash',str(SCRIPT),'backup','--root',str(self.root)],capture_output=True,text=True)
        self.assertNotEqual(x.returncode,0)
        program=SCRIPT.read_text().split("<<'MORHON_ODOO19_PY'\n",1)[1].rsplit('\nMORHON_ODOO19_PY',1)[0]
        load_fn=next(n for n in ast.parse(program).body if isinstance(n,ast.FunctionDef) and n.name=='load')
        guard_lines=[n.lineno for n in load_fn.body if isinstance(n,ast.Assert) and
                     any(key in ast.unparse(n.test) for key in ("meta['installer_version']", "meta['image']"))]
        self.assertEqual(len(guard_lines),2)
        self.assertTrue(any(f'line {line}, in load' in x.stderr for line in guard_lines),x.stderr)
        self.assertFalse((self.root/'backups').exists())
        self.assertEqual(before,{str(p.relative_to(self.root)):hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in self.root.rglob('*') if p.is_file()})

    def test_previous_818_is_refused(self):self.reject_old('8.18','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261230-customs5-46a53ea62a68@sha256:4a2c32982ce2b18cf54e5bcfd426e039b4993326e98852ec878a6df16daad6ef')

    def test_previous_817_is_refused(self):self.reject_old('8.17','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261229-flow32-e37e3dfbdf5b@sha256:fed64254d87b5cc784f92fc7e86db211aa459f4a58207c9356978dee4493b6df')

    def test_previous_816_is_refused(self):self.reject_old('8.16','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261229-flow31-df9e0895d724@sha256:761e27f26ec865864e0c3d250ab8b0922e9283f90cccf98e7a27f19ed544ae11')

    def test_previous_815_is_refused(self):self.reject_old('8.15','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261224-mail84-1a6aee92521f@sha256:575dc96953240159c5c562e3038622d1fda52e2b480327b64e6145782f12016a')

    def test_previous_814_is_refused(self):self.reject_old('8.14','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261223-molly24-4df9a270481b@sha256:eda0cbfacd357860ffc8ff8dc6838bec8599926ed80578a05205da75698803d7')

    def test_previous_813_is_refused(self):self.reject_old('8.13','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261222-mail83-54a7dad67ec7@sha256:67277a340bb11ae23a1c3ae62d727e42fce6dea4e867496bf0631f29539b15c5')

    def test_previous_812_is_refused(self):self.reject_old('8.12','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261222-molly23-f5c7450a8b99@sha256:3e8c5ca48167f3bbdefa48ff1c1d726bbf236e9cf9f8c424e9ec0f3247096e81')

    def test_previous_811_is_refused(self):self.reject_old('8.11','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261221-molly22-c20651b97fe9@sha256:f867dfbf776323ecc231a4174ef8ef20c12a86d503c0bd93aebc7d4ea516e243')

    def test_pre_move_810_instance_requires_matching_installer(self):
        previous='registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261218-mail82-8063b5bd42e4@sha256:7f81612d0e6b8cfe97377258660fbbff28d744e7a202899c0bc1346bbb65a279'
        self.reject_old('8.10', previous)

    def test_original810_image_is_refused_without_adoption(self):
        previous='registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo_public:19-20261218-mail82-8063b5bd42e4@sha256:7f81612d0e6b8cfe97377258660fbbff28d744e7a202899c0bc1346bbb65a279'
        self.reject_old('8.10', previous.replace('/morhon_odoo_public:', '/morhon_odoo:'))

    def test_original89_image_is_refused_without_adoption(self):self.reject_old('8.9','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo:19-20261211-workflow24-e9a3d1eab21f@sha256:fe4bac8b73fae18d8750543a8d9e101b06a2d1af09ad31e28df6ae5a0dae7d02')

    def test_original88_image_is_refused_without_adoption(self):self.reject_old('8.8','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo:19-20261208-workflow21-ce84f84ab79a@sha256:6652b4ad4af0bc01e13aee902cc8772f4b6dc78ae7d8fe13cc73ebce51adec67')

    def test_original87_image_is_refused_without_adoption(self):self.reject_old('8.7','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo:19-20261206-mail80-72ac5da063fb@sha256:67e0903c738df0a27c9432caf2c9acb355f1b38194774188745055d6df709a08')

    def test_original86_image_is_refused_without_adoption(self):self.reject_old('8.6','registry.cn-hangzhou.aliyuncs.com/morhon_hub/morhon_odoo:19-20261203-ai144-crm13-610f8b3395b1@sha256:7bfe4756e662f6b6753b24e0f359ea3418a895820b3b413611e17eb1b4442dae')

    def test_original85_image_is_refused_without_adoption(self):self.reject_old('8.5')
    def test_original84_image_is_refused_without_adoption(self):self.reject_old('8.4')

    def test_generated_runtime_verifier_accepts_current_modules_and_rejects_old(self):
        source=(HERE/'installer.py').read_text()
        generated=SCRIPT.read_text().split("<<'MORHON_ODOO19_PY'\n",1)[1].rsplit('\nMORHON_ODOO19_PY',1)[0]
        def verifier(raw):
            install=next(n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name=='install')
            return next(ast.literal_eval(n.value) for n in ast.walk(install) if isinstance(n,ast.Assign)
                        and any(isinstance(t,ast.Name) and t.id=='verify' for t in n.targets))
        self.assertEqual(verifier(source),verifier(generated))
        module_names=ast.literal_eval(next(n.value for n in ast.parse(source).body
            if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='MODULES' for t in n.targets))).split(',')
        versions={name:'19.0.fixture' for name in module_names}
        versions['mh_ai_crm']='19.0.1.10.14'
        versions['mail_advance']='19.0.1.65.84'
        versions['mh_ai_assistant']='19.0.1.0.24'
        versions['mh_customs_documents']='19.0.1.1.6'
        versions['mh_trade_workflow']='19.0.1.1.33'
        versions['mh_whatsapp']='19.0.1.0.10'
        versions['sale_advance']='19.0.1.0.3'
        versions['social_marketing']='19.0.1.0.3'
        image=Path(self.temp.name)/'image'
        for name,version in versions.items():
            p=image/name/'__manifest__.py';p.parent.mkdir(parents=True)
            p.write_text(repr({'version':version}))
        class Module:
            state='installed'
            def __init__(self,version):self.latest_version=version
            def __len__(self):return 1
        class Models:
            def search(self,domain):return Module(actual[domain[0][2]])
        class Environment:
            def __getitem__(self,name):
                assert name=='ir.module.module'
                return Models()
        actual=dict(versions)
        with patch('pathlib.Path',side_effect=lambda name:image if name=='/mnt/custom' else None):
            exec(compile(verifier(generated),'actual-generated-install-verifier','exec'),{'env':Environment()})
            for name, old in [('mh_ai_assistant', '19.0.1.0.23'), ('mh_customs_documents', '19.0.1.1.5'), ('mh_trade_workflow', '19.0.1.1.32'), ('mh_whatsapp', '19.0.1.0.9'), ('mh_customs_documents', '19.0.1.1.4'), ('mh_trade_workflow', '19.0.1.1.31'), ('mh_trade_workflow', '19.0.1.1.27'), ('mh_customs_documents', '19.0.1.1.3'), ('mh_trade_workflow', '19.0.1.1.26'), ('mail_advance', '19.0.1.65.83'), ('mail_advance', '19.0.1.65.82'), ('mail_advance', '19.0.1.65.80'), ('mh_ai_assistant', '19.0.1.0.22'), ('mh_trade_workflow', '19.0.1.1.25'), ('mh_ai_assistant', '19.0.1.0.21'), ('mh_ai_assistant', '19.0.1.0.20'), ('mh_ai_crm', '19.0.1.10.13'), ('mh_trade_workflow', '19.0.1.1.24'), ('sale_advance', '19.0.1.0.2'), ('social_marketing', '19.0.1.0.2')]:
                actual[name]=old
                with self.subTest(module=name), self.assertRaises(AssertionError):
                    exec(compile(verifier(generated),'actual-install-verifier','exec'),{'env':Environment()})
                actual[name]=versions[name]
            actual['mail_advance']='19.0.1.65.79'
            with self.assertRaises(AssertionError):
                exec(compile(verifier(generated),'actual-generated-install-verifier','exec'),{'env':Environment()})
            actual['mail_advance']='19.0.1.65.84'
            actual['mh_ai_crm']='19.0.1.10.12'
            with self.assertRaises(AssertionError):
                exec(compile(verifier(generated),'actual-generated-install-verifier','exec'),{'env':Environment()})


if __name__=='__main__':unittest.main(verbosity=2)
