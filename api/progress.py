from contextlib import contextmanager
from types import ModuleType, SimpleNamespace
from typing import Callable, Generator


@contextmanager
def track_tqdm_progress(
    module: ModuleType,
    progress_callback: Callable[[int], None],
    *,
    nested=False,
) -> Generator[None, None, None]:
    original = getattr(module, "tqdm")
    tqdm_class = getattr(original, "tqdm") if nested else original

    class ProgressTqdm(tqdm_class):
        def _report_progress(self, current):
            if self.total and current > 0:
                progress = round(current * 100 / self.total)
                progress_callback(max(1, min(99, progress)))

        def update(self, n=1):
            result = super().update(n)
            self._report_progress(self.n)
            return result

        def __iter__(self):
            current = 0
            for item in super().__iter__():
                yield item
                current += 1
                self._report_progress(current)

    replacement = (
        SimpleNamespace(tqdm=ProgressTqdm)
        if nested
        else ProgressTqdm
    )
    setattr(module, "tqdm", replacement)
    try:
        yield
    finally:
        setattr(module, "tqdm", original)
