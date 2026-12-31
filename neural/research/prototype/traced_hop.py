"""CPU-only single-hop graph for the fixed complex cascade, research only."""
import torch
from causal_separator import FREQ, Stream


class TracedHop(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        example = torch.zeros(1, 1, 2, FREQ, dtype=torch.complex64)
        _, state = model(example)
        self.zero = tuple(torch.zeros_like(v) for v in state)
        graph = torch.jit.trace(model.eval(), (example, self.zero))
        self.graph = torch.jit.freeze(graph.eval())
        # Stream checks the input type and device against a model parameter.
        self.anchor = torch.nn.Parameter(torch.empty(0), requires_grad=False)

    def forward(self, spectrum, state=None):
        if spectrum.shape != (1, 1, 2, FREQ) or spectrum.dtype != torch.complex64:
            raise ValueError('Expected a single CPU stereo hop')
        return self.graph(spectrum, self.zero if state is None else state)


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
