"""Multinomial logistic regression: no hidden layer."""
import numpy as np


class Linear:
    def __init__(self, inputs, classes, rng):
        self.params = {
            "w": rng.normal(0.0, 0.01, (inputs, classes)).astype(np.float32),
            "b": np.zeros(classes, dtype=np.float32),
        }

    def forward(self, x):
        return x @ self.params["w"] + self.params["b"], x

    def backward(self, cache, grad_logits):
        x = cache
        return {"w": x.T @ grad_logits, "b": grad_logits.sum(axis=0)}


entry = Linear
