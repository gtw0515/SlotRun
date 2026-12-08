"""Stochastic gradient descent with momentum."""
import numpy as np


class SGD:
    def __init__(self, learning_rate=0.05, momentum=0.9):
        self.learning_rate = learning_rate
        self.momentum = momentum
        self.velocity = None

    def step(self, params, grads):
        if self.velocity is None:
            self.velocity = {name: np.zeros_like(value) for name, value in params.items()}
        for name, grad in grads.items():
            self.velocity[name] = self.momentum * self.velocity[name] + grad
            params[name] -= self.learning_rate * self.velocity[name]


entry = SGD
