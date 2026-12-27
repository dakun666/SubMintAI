import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import whisper_cpp as cpp


class WhisperCpp(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.model = self.root/'test model.bin'
        self.audio = np.zeros(16000, dtype=np.float32)
        self.audio[:4] = [-1, -.5, .5, 1]
        self.payload = dict(result=dict(language='ja'), transcription=[
            dict(offsets={'from':100, 'to':900}, text=' こんにちは。 ')])
        for mock in (patch.object(cpp, 'ROOT', self.root), patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY='0'))):
            mock.start()
            self.addCleanup(mock.stop)

    def test_local_executable_and_probe(self):
        with patch.object(cpp.shutil,'which',return_value=None) as which, patch.object(cpp.subprocess,'run') as run:
            self.assertEqual(cpp.probe(),'missing')
            with self.assertRaisesRegex(RuntimeError,'not found'):
                cpp.decode(self.model,self.audio,None,None)
            run.assert_not_called()
            name = which.call_args.args[0]
            fallback = self.root/name
            which.return_value = str(fallback)
            self.assertEqual(cpp.executable(),fallback)
            local = self.root/'.submint/whisper.cpp'/name
            local.parent.mkdir(parents=True)
            local.touch(mode=0o755)
            self.assertEqual(cpp.executable(),local)
            run.return_value = subprocess.CompletedProcess([],0,'','--output-json --output-file --no-gpu')
            self.assertEqual(cpp.probe(),'')
            self.assertEqual(run.call_args.args[0], [str(local),'--help'])
            run.return_value = subprocess.CompletedProcess([],0,'','other CLI')
            self.assertEqual(cpp.probe(),'broken')
            run.side_effect = subprocess.TimeoutExpired('probe',5)
            self.assertEqual(cpp.probe(),'broken')

    def success(self, cmd, cwd, **kwargs):
        self.assertEqual(cmd[cmd.index('-m')+1], str(self.model.resolve()))
        self.assertIn('-oj',cmd)
        with wave.open(str(Path(cwd)/cmd[cmd.index('-f')+1]),'rb') as stream:
            self.assertEqual(stream.getparams()[:4], (1,2,16000,16000))
            self.assertEqual(np.frombuffer(stream.readframes(4),dtype='<i2').tolist(), [-32768,-16384,16384,32767])
        path = Path(cwd)/(cmd[cmd.index('-of')+1]+'.json')
        path.write_text(json.dumps(self.payload,ensure_ascii=False),'utf8')
        return subprocess.CompletedProcess(cmd,0,stderr='whisper_backend_init_gpu: using Vulkan0 backend\n')

    @patch('whisper_cpp.executable',return_value=Path('whisper-cli'))
    def test_decode_unicode_and_millisecond_offsets(self, exe):
        with patch.object(cpp.subprocess,'run',side_effect=self.success) as run:
            result = cpp.decode(self.model,self.audio,None,'two words')
            self.assertEqual(result, ('ja',[dict(start=.1,end=.9,text='こんにちは。')],'Vulkan0'))
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[cmd.index('-l')+1],'auto')
            self.assertEqual(cmd[cmd.index('--prompt')+1],'two words')
            self.assertNotIn('-ng',cmd)
            self.assertFalse(Path(run.call_args.kwargs['cwd']).exists())

    def test_backend_evidence(self):
        self.assertEqual(cpp._backend('use gpu = 1\nwhisper_backend_init_gpu: found GPU device 0: Vulkan0'),'unknown')
        self.assertEqual(cpp._backend('whisper_backend_init_gpu: no GPU found'),'CPU')
        selected = 'whisper_backend_init_gpu: using Metal backend\n'
        self.assertEqual(cpp._backend(selected),'Metal')
        self.assertEqual(cpp._backend(selected+'whisper_backend_init_gpu: failed to initialize Metal backend'),'CPU')

    @patch('whisper_cpp.executable',return_value=Path('whisper-cli'))
    def test_cpu_override_and_gpu_retry(self, exe):
        def gpu_failure(cmd, **kwargs):
            if '-ng' not in cmd:
                return subprocess.CompletedProcess(cmd,1,stderr='Vulkan error: out of memory')
            return self.success(cmd,**kwargs)
        for force,calls in [('0',2),('1',1)]:
            with patch.object(os, 'environ', dict(os.environ, SUBMINT_CPU_ONLY=force)), patch.object(cpp.subprocess,'run',side_effect=gpu_failure) as run:
                self.assertEqual(cpp.decode(self.model,self.audio,'ja',None)[2],'CPU')
                self.assertEqual(run.call_count,calls)
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[cmd.index('-l')+1],'ja')
                self.assertNotIn('--prompt',cmd)

    @patch('whisper_cpp.executable',return_value=Path('whisper-cli'))
    def test_failures(self, exe):
        with patch.object(cpp.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'audio'):
                cpp.decode(self.model,np.array([np.nan]),None,None)
            run.assert_not_called()
            run.side_effect = [subprocess.CompletedProcess([],2,stderr='private model text'),
                               subprocess.TimeoutExpired('decode',1), OSError(),
                               subprocess.CompletedProcess([],0,stderr='')]
            for message in ('exit 2','timed out','Cannot start','Invalid whisper-cli JSON'):
                with self.assertRaisesRegex((RuntimeError,ValueError),message) as error:
                    cpp.decode(self.model,self.audio,None,None)
                self.assertNotIn('private',str(error.exception))

    def test_invalid_results(self):
        path = self.root/'out.json'
        for segment in [None, {}, dict(offsets={'from':100, 'to':50}, text='bad'),
                        dict(offsets={'from':True, 'to':180}, text='bad'),
                        dict(offsets={'from':100, 'to':180}, text=123)]:
            path.write_text(json.dumps(dict(result=dict(language='en'),transcription=[segment])))
            with self.assertRaisesRegex(ValueError,'Invalid whisper-cli JSON'):
                cpp._read(path,1)
