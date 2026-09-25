"""Supplied deterministic oracles, never automatic GUI understanding."""
from pathlib import Path
from .legacy import engine


def region_scores(actual, reference, oracle):
    """Every registered semantic region must pass; blank page area cannot mask text loss."""
    graphics = engine(2).graphics
    return [{'id': r['id'], **graphics.render_score(
        graphics.normalize_image(actual, {**oracle, 'crop':r['crop'], 'dimensions':r['crop'][2:]}),
        graphics.normalize_image(reference, {**oracle, 'crop':r['crop'], 'dimensions':r['crop'][2:]}), oracle)}
        for r in oracle['regions']]


class WindowObserver:
    """Three PID-scoped captures at preregistered elapsed times."""
    def __init__(self, oracle, capture_tool, output):
        from PIL import Image
        self.oracle, self.capture_tool, self.output = oracle, capture_tool, output
        self.captures = []
        v2 = engine(2)
        with Image.open(oracle['reference']) as image:
            self.reference_image = image.copy()
            self.reference = v2.graphics.normalize_image(image, oracle)

    def __call__(self, pid, elapsed):
        index = len(self.captures)
        if index < len(self.oracle['capture_seconds']) and elapsed >= self.oracle['capture_seconds'][index]:
            result = engine(2).capture(self.capture_tool, pid, self.output / ('capture-%d.png'%index), self.oracle, self.reference)
            if result.get('capture_available'):
                from PIL import Image
                try:
                    with Image.open(result['capture_path']) as image:
                        result['regions'] = region_scores(image, self.reference_image, self.oracle)
                    result['metrics']['whole_image_score'] = result['metrics']['score']
                    result['metrics']['score'] = min(r['score'] for r in result['regions'])
                except (ValueError, OSError) as error:
                    result.update(capture_available=False,error=str(error))
                    result.pop('metrics', None)
            result['elapsed_seconds'] = elapsed
            self.captures.append(result)

    def result(self):
        scores = [c.get('metrics',{}).get('score') for c in self.captures]
        validation = engine(2).graphics.validate_repeats(scores, self.oracle)
        complete = len(scores) == 3 and all(s is not None for s in scores)
        status = ('PASS' if validation['reliable_success'] else 'FAIL' if complete
                  and validation['spread'] <= self.oracle['max_score_spread'] else 'UNAVAILABLE')
        return {'status': status, 'kind': 'window_image', 'oracle_sha256': self.oracle['sha256'],
                'observation_bound': True, 'scope': self.oracle['scope'],
                'captures': self.captures, 'measurement': validation,
                'limitation': 'Supplied fixed document/scene only; hidden windows or missing captures remain UNKNOWN.'}
