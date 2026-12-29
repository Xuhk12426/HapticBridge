"""Causal estimators for the V2 fine bank. No waveform reconstruction."""
import hashlib
import json
import time
import numpy as np
import torch
from torch import nn
from local_guard import Pause

FEATURES = 42
KINDS = ('gru', 'tcn', 'hybrid', 'split')


class Temporal(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.body = nn.Sequential(nn.ConstantPad1d((2*d, 0), 0),
                                  nn.Conv1d(96, 96, 3, dilation=d, groups=96),
                                  nn.Conv1d(96, 96, 1), nn.SiLU())

    def forward(self, x):
        return x + self.body(x)


class Candidate(nn.Module):
    def __init__(self, kind):
        super().__init__()
        if kind not in KINDS:
            raise ValueError(kind)
        self.kind = kind
        if kind == 'split':
            self.encoders = nn.ModuleList(nn.Linear(n, 24) for n in (9, 12, 12, 9))
        else:
            self.embed = nn.Linear(42, 96)
        if kind in ('tcn', 'hybrid'):
            self.conv = nn.Sequential(*(Temporal(d) for d in
                                        ([1,2,4,8,16] if kind == 'tcn' else [1,2])))
        if kind != 'tcn':
            self.rnn = nn.GRU(96, 96, batch_first=True)
        self.out = nn.Linear(96, 28)

    def initial(self, batch):
        return torch.zeros(1, batch, 96)

    def forward(self, x, state):
        bands = x.reshape(x.size(0), x.size(1), 14, 3)
        e = torch.log(1 + 10000 * bands[..., :2]) / 4
        x = torch.cat([e, bands[..., 2:]], -1).flatten(2)
        if self.kind == 'split':
            x = torch.cat([layer(z) for layer, z in zip(self.encoders,
                          x.split((9,12,12,9), -1))], -1)
        else:
            x = self.embed(x)
        if hasattr(self, 'conv'):
            x = self.conv(x.transpose(1,2)).transpose(1,2)
        if hasattr(self, 'rnn'):
            x, state = self.rnn(x, state)
        return self.out(x).sigmoid(), state


class Hop(nn.Module):
    def __init__(self, net):
        super().__init__()
        self.net = net
        self.register_buffer('zero', net.initial(1))

    def forward(self, features):
        return self.net(features, self.zero)[0][:, -1]


def export(net, samples, directory, calibration, guard=None):
    import onnxruntime as ort
    from onnxruntime.quantization import (quantize_dynamic, QuantType, quantize_static,
                                          CalibrationDataReader)
    directory.mkdir(parents=True, exist_ok=True)
    fp = directory / 'model.onnx'
    hop = Hop(net.cpu().eval())
    samples = samples.cpu().contiguous()
    torch.onnx.export(hop, samples[:1], str(fp), opset_version=17,
                      input_names=['features'], output_names=['mask'], dynamo=False)
    with torch.no_grad():
        expected = torch.cat([hop(s[None]) for s in samples]).numpy()

    class Reader(CalibrationDataReader):
        def __init__(self):
            self.rows = iter(calibration.cpu().numpy())
        def get_next(self):
            row = next(self.rows, None)
            return None if row is None else {'features': row[None]}

    report = {}
    for mode in ('fp32', 'dynamic', 'static'):
        if guard:
            guard.check()
        path = fp if mode == 'fp32' else directory / (mode+'.onnx')
        try:
            if mode == 'dynamic':
                quantize_dynamic(str(fp), str(path), op_types_to_quantize=['MatMul'],
                                 weight_type=QuantType.QInt8)
            if mode == 'static':
                quantize_static(str(fp), str(path), Reader(), op_types_to_quantize=['MatMul'])
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = opts.inter_op_num_threads = 1
            session = ort.InferenceSession(str(path), opts, providers=['CPUExecutionProvider'])
            def infer(i):
                return session.run(None, {'features': samples_np[i % len(samples_np)][None]})[0]
            samples_np = samples.numpy()
            actual = np.concatenate([infer(i) for i in range(len(samples_np))])
            error = float(np.max(abs(expected-actual)))
            if not np.isfinite(error) or (mode == 'fp32' and error > 1e-5):
                raise ValueError(f'ORT mismatch {error}')
            times = []
            for i in range(550):
                if guard and i%50==0:
                    guard.check()
                start = time.perf_counter_ns()
                infer(i)
                times.append((time.perf_counter_ns()-start)/1e6)
            meta = dict(abi=1, qualified=False, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            path.with_suffix('.onnx.json').write_text(json.dumps(meta))
            report[mode] = dict(**meta, max_error=error, bytes=path.stat().st_size,
                                ms_p50_p95_p99=np.percentile(times[50:], [50,95,99]).tolist())
        except Pause:
            raise
        except Exception as exc:
            if mode == 'fp32':
                raise
            report[mode] = dict(error=str(exc))
    return report
