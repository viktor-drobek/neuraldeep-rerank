"""Exercise the installed shell entry point; curl is always a local stub."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

CLIENT = Path(__file__).resolve().parents[1] / 'scripts/client.sh'
OP = 'rerank'
OWN = 'NEURALDEEP_RERANK_API_KEY'


class CheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.calls = self.home / 'calls'
        curl = self.home / 'curl'
        curl.write_text('''#!/bin/sh
set -eu
printf 'call\\n' >> "$HOME/calls"
[ "$1" = -q ]
shift
while [ "$#" -gt 0 ]; do
  case "$1" in
    --noproxy) [ "$2" = '*' ]; direct=yes; shift 2;;
    --request) [ "$2" = GET ]; method=yes; shift 2;;
    --header) [ "$2" = @- ]; read -r header; [ "$header" = "Authorization: Bearer synthetic-key" ]; auth=yes; shift 2;;
    --output) dest=$2; shift 2;;
    --write-out) [ "$2" = '%{http_code}' ]; shift 2;;
    --max-time|--max-filesize) shift 2;;
    --silent|--show-error) shift;;
    https://api.neuraldeep.ru/v1/limits) url=yes; shift;;
    *) exit 91;;
  esac
done
[ "$direct$method$auth$url" = yesyesyesyes ]
printf '%s' "$BODY" > "$dest"
printf 'private-stderr' >&2
printf '%s' "$CODE"
exit "$RC"
''', encoding='utf-8')
        curl.chmod(0o700)
        self.env = dict(PATH=f'{self.home}:/usr/bin:/bin', HOME=tmp.name, TMPDIR=tmp.name,
                        CODDY_HOME=tmp.name, HTTPS_PROXY='http://invalid.invalid',
                        BODY='{"key":{"billing_mode":"wallet"},"private-body":true}', CODE='200', RC='0')

    def invoke(self, command='check', **env):
        p = subprocess.run([CLIENT, command, OP, '--wallet-limit', '999'], cwd=self.home,
                           env={**self.env, **env}, capture_output=True, text=True, timeout=5)
        self.assertEqual(p.stderr, '')
        for marker in ('synthetic-key', 'private-body', 'private-stderr'):
            self.assertNotIn(marker, p.stdout)
        result = json.loads(p.stdout)
        self.assertEqual(result['status'], 'blocked')
        self.assertFalse((self.home / 'job-state.json').exists())
        self.assertFalse((self.home / 'result.bin').exists())
        return ' '.join(result['errors'])

    def test_limits_only(self):
        for credentials in ({OWN: 'synthetic-key', 'NEURALDEEP_API_KEY': 'wrong'},
                            {'NEURALDEEP_API_KEY': 'synthetic-key'}):
            self.assertIn('wallet', self.invoke(**credentials).lower())
        self.assertEqual(self.calls.read_text().splitlines(), ['call'] * 2)

    def test_failures(self):
        for fields, reason in [({'CODE': '401'}, 'HTTP 401'), ({'CODE': '302'}, 'HTTP 302'),
                               ({'RC': '28'}, 'request failed'), ({'BODY': 'private-body'}, 'Unrecognized limits schema'),
                               ({'BODY': '{}'}, 'Unrecognized limits schema'),
                               ({'BODY': '{"key":{"billing_mode":"subscription"}}'}, 'Subscription billing schema')]:
            with self.subTest(fields=fields):
                self.assertIn(reason, self.invoke(**{OWN: 'synthetic-key'}, **fields))

    def test_local_blocks(self):
        (self.home / '.env').write_text(f'{OWN}=synthetic-key\n')
        self.assertIn('credential', self.invoke())
        self.invoke('run', **{OWN: 'synthetic-key'})
        self.assertFalse(self.calls.exists())
if __name__ == "__main__":
    unittest.main()
