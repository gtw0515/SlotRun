"""A two-layer perceptron with one ReLU hidden layer."""
import numpy as np


class MLP:
    def __init__(self, inputs, classes, rng, hidden=128):
        self.params = {
            "w1": rng.normal(0.0, 1.0 / np.sqrt(inputs), (inputs, hidden)).astype(np.float32),
            "b1": np.zeros(hidden, dtype=np.float32),
            "w2": rng.normal(0.0, 1.0 / np.sqrt(hidden), (hidden, classes)).astype(np.float32),
            "b2": np.zeros(classes, dtype=np.float32),
        }

    def forward(self, x):
        params = self.params
        hidden = np.maximum(x @ params["w1"] + params["b1"], 0.0)
        return hidden @ params["w2"] + params["b2"], (x, hidden)

    def backward(self, cache, grad_logits):
        x, hidden = cache
        params = self.params
        grad_hidden = (grad_logits @ params["w2"].T) * (hidden > 0.0)
        return {
            "w2": hidden.T @ grad_logits,
            "b2": grad_logits.sum(axis=0),
            "w1": x.T @ grad_hidden,
            "b1": grad_hidden.sum(axis=0),
        }


entry = MLP
