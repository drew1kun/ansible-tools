import io
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import unittest

validator = pathlib.Path(__file__).resolve().parents[1] / 'lib/validate_artifact.py'

def fixture(path, extra):
    info = dict(namespace='example', name='demo', version='1.0.0', readme='README.md')
    files = {'MANIFEST.json':json.dumps(dict(collection_info=info)), 'README.md':'Demo',
             'roles/sample/README.md':'Sample', **extra}
    with tarfile.open(path,'w:gz') as tar:
        for name, content in files.items():
            item = tarfile.TarInfo(name)
            data = content.encode()
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))

class Validation(unittest.TestCase):
    def test_archives(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d)/'demo.tar.gz'
            for name, extra, expected in [
                ('clean',{},0),('config',{'ansible.cfg':'token = TEST_VALUE'},1),
                ('nested',{'other/.ansible/cache':'file'},1),
                ('env',{'roles/sample/.env.local':'TEST_VALUE'},1),
                ('secret',{'vars/main.yml':'api_token: TEST_VALUE'},1),
                ('role',{'roles/sample/README.md':'  '},1),
                ('unsafe',{'../escape':'example'},1),
                ('private',{'example':'-----BEGIN OPENSSH PRIVATE KEY-----'},1),
                ('malformed',{'MANIFEST.json':'bad'},1)]:
                with self.subTest(case=name):
                    fixture(path,extra)
                    p = subprocess.run([sys.executable,str(validator),str(path)],capture_output=True)
                    self.assertEqual(p.returncode,expected,p.stderr)
                    self.assertNotIn(b'TEST_VALUE',p.stdout+p.stderr)

if __name__ == '__main__':
    unittest.main()
