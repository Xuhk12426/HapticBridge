"""CPU-only single-hop graph for the fixed complex cascade, research only."""
import torch
from causal_separator import FREQ, Stream


def _zero_state(state):
    # POC4 multiscale state is a nested tuple: each head carries its short
    # cache plus a tuple of dilated caches. Never flatten or discard history.
    if isinstance(state, torch.Tensor):
        return torch.zeros_like(state)
    if isinstance(state, tuple):
        return tuple(_zero_state(value) for value in state)
    raise ValueError('Expected a tensor or nested tensor tuple state')


def _check_state(state, reference):
    if isinstance(reference, tuple):
        if not isinstance(state, tuple) or len(state) != len(reference):
            raise ValueError('Unexpected traced state structure')
        for value, expected in zip(state, reference):
            _check_state(value, expected)
    elif (not isinstance(state, torch.Tensor) or state.shape != reference.shape
          or state.dtype != reference.dtype or state.device != reference.device):
        raise ValueError('Unexpected traced state tensor')


class TracedHop(torch.nn.Module):
    @torch.no_grad()
    def __init__(self, model):
        super().__init__()
        model.eval()
        if any(p.device.type != 'cpu' or p.dtype != torch.float32
               for p in model.parameters()):
            raise ValueError('Expected a CPU float32 cascade')
        example = torch.zeros(1, 1, 2, FREQ, dtype=torch.complex64)
        _, state = model(example)
        self.zero = _zero_state(state)
        graph = torch.jit.trace(model.eval(), (example, self.zero))
        self.graph = torch.jit.freeze(graph.eval())
        # Stream checks the input type and device against a model parameter.
        self.anchor = torch.nn.Parameter(torch.empty(0), requires_grad=False)

    def forward(self, spectrum, state=None):
        if (spectrum.shape != (1, 1, 2, FREQ)
                or spectrum.dtype != torch.complex64
                or spectrum.device.type != 'cpu'):
            raise ValueError('Expected a single CPU stereo hop')
        state = self.zero if state is None else state
        _check_state(state, self.zero)
        return self.graph(spectrum, state)


@torch.no_grad()
def checked_graph(model):
    graph = TracedHop(model).eval()
    ref, candidate = Stream(model), Stream(graph)
    rng = torch.Generator().manual_seed(998)
    error = 0.
    for length in (240, 1, 509, 240, 4097, 17, 240):
        x = torch.randn(1, 2, length, generator=rng)*.07
        for a, b in [(ref.push(x), candidate.push(x))]:
            if a.start != b.start or a.samples.shape != b.samples.shape:
                raise ValueError('Timestamp mismatch')
            if a.samples.numel():
                error = max(error, (a.samples-b.samples).abs().max().item())
    a, b = ref.flush(), candidate.flush()
    torch.testing.assert_close(a.samples, b.samples, atol=2e-6, rtol=0)
    error = max(error, (a.samples-b.samples).abs().max().item())
    if not error <= 2e-6:
        raise ValueError('Graph mismatch')
    return graph, error
