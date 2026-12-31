"""Research simulation of timestamp ownership, no product route or device I/O."""
from collections import deque
import torch


class Playout:
    """Single consumer. Deliver at most one selected stereo block per tick.

    The worker posts complete inference blocks tagged by session and source
    index. Raw fallback follows the same fixed delay. Reset on every handoff.
    """
    def __init__(self, delay=3):
        if delay < 1:
            raise ValueError('positive delay required')
        self.delay = delay
        self.epoch = 0
        self.reset()

    def reset(self):
        self.epoch += 1
        self.raw = deque()
        self.ready = {}
        self.index = 0
        self.missed = 0

    def submit(self, epoch, index, prediction):
        if (epoch != self.epoch or index in self.ready or
                not self.index-len(self.raw) <= index < self.index):
            return False
        source = self.raw[index-(self.index-len(self.raw))]
        if (prediction.shape != source.shape or prediction.dtype != source.dtype or
                prediction.device != source.device or not torch.isfinite(prediction).all()
                or (prediction < -1).any() or (prediction > 32767/32768).any()):
            return False
        self.ready[index] = prediction.detach().clone()
        return True

    def tick(self, source):
        if source.shape != (2,240) or not torch.isfinite(source).all() or (source < -1).any() or (source > 32767/32768).any():
            raise ValueError('invalid 5 ms normalized stereo block')
        self.raw.append(source.detach().clone())
        self.index += 1
        if len(self.raw) <= self.delay:
            return None
        idx = self.index-len(self.raw)
        raw = self.raw.popleft()
        predicted = self.ready.pop(idx,None)
        self.missed += int(predicted is None)
        return self.epoch,idx,raw if predicted is None else predicted
