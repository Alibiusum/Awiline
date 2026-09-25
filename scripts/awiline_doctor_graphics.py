"""Deterministic render measurement and identity-independent graphics decisions."""
import io
import math
import statistics
import numpy as np
from PIL import Image, ImageCms


def normalize_image(image, oracle):
    if oracle['colorspace'] != 'sRGB': raise ValueError('only an explicit sRGB oracle is supported')
    image = image.copy()
    profile = image.info.get('icc_profile')
    if profile:
        alpha = image.convert('RGBA').getchannel('A')
        image = ImageCms.profileToProfile(image.convert('RGB'), ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                          ImageCms.createProfile('sRGB'), outputMode='RGB')
        image.putalpha(alpha)
    if oracle.get('crop') is not None:
        x,y,w,h = oracle['crop']
        if min(x,y) < 0 or min(w,h) <= 0 or x+w > image.width or y+h > image.height:
            raise ValueError('crop outside captured image')
        image = image.crop((x,y,x+w,y+h))
    image = image.convert('RGBA')
    background = Image.new('RGBA', image.size, tuple(oracle['alpha_background']) + (255,))
    image = Image.alpha_composite(background, image).convert('RGB')
    dimensions = tuple(oracle['dimensions'])
    if min(dimensions) < 2: raise ValueError('dimensions must be at least 2 pixels')
    # Reject aspect-ratio changes; a window/capture geometry error is not render quality.
    if abs(image.width / image.height - dimensions[0] / dimensions[1]) > .001:
        raise ValueError('capture aspect ratio does not match oracle')
    image = image.resize(dimensions, Image.Resampling.BOX)
    return np.asarray(image, dtype=np.uint8)


def render_score(actual, reference, oracle):
    if actual.shape != reference.shape or actual.ndim != 3 or actual.shape[2] != 3:
        raise ValueError('normalized RGB shapes must match')
    if min(actual.shape[:2]) < 2 or any(not np.isfinite(a).all() or np.any(a<0) or np.any(a>255) for a in (actual,reference)):
        raise ValueError('RGB inputs must be finite 0..255 values, at least 2 by 2')
    a = actual.astype(np.float64) / 255.; b = reference.astype(np.float64) / 255.
    absolute = np.abs(a-b)
    mae = float(absolute.mean())
    fraction = float(np.mean(np.max(absolute,axis=2) <= oracle['pixel_tolerance']/255.))
    # Signed luminance gradients measure shape/edge differences, independent of a backend's name.
    weights = np.array([.2126,.7152,.0722])
    ga = a @ weights; gb = b @ weights
    edges = [np.abs(np.diff(ga,axis=i)-np.diff(gb,axis=i)).mean() for i in (0,1)]
    edge_error = float(np.mean(edges))/2.
    score = .6*(1-mae) + .3*fraction + .1*(1-edge_error)
    return {'score': round(max(0.,min(1.,score)),8), 'normalized_mae': round(mae,8),
            'pixels_within_tolerance': round(fraction,8), 'edge_error': round(edge_error,8),
            'formula': '0.6*(1-MAE)+0.3*pixel_fraction_within_tolerance+0.1*(1-edge_error)'}


def classify_graphics(signals, score, oracle):
    if signals.get('device_created') is False or signals.get('window_created') is False or signals.get('frames_presented') == 0:
        return 'GRAPHICS_INIT'
    if signals.get('visible_window') is False or not signals.get('capture_available') or score is None or not math.isfinite(score):
        return 'UNMEASURABLE'
    if not signals.get('device_created') or not signals.get('window_created') or not signals.get('frames_presented'):
        return 'UNMEASURABLE'
    return 'NO_GRAPHICS_FAILURE' if score >= oracle['threshold'] else 'GRAPHICS_OUTPUT'


def rank_graphics_candidates(baseline, catalog, api, architecture, host):
    eligible = [c for c in catalog if c['id'] != baseline['id'] and c.get('available') is True
                and api in c['apis'] and architecture in c['architectures'] and host in c['host_architectures']]
    def delta(candidate):
        before = baseline.get('changes', {}); after = candidate.get('changes', {})
        return sum(before.get(k) != after.get(k) for k in set(before) | set(after))
    return sorted(eligible,key=lambda c:(delta(c),c['id']))


def graphics_progress(baseline, candidate, oracle):
    if candidate is None: return 'DIFFERENT_FAILURE'
    if candidate >= oracle['threshold']: return 'FUNCTIONAL_SUCCESS'
    if candidate < baseline - oracle['progress_delta']: return 'REGRESSED'
    if candidate >= baseline + oracle['progress_delta']: return 'PROGRESSED'
    return 'SAME_FAILURE'


def select_best(records):
    eligible = [r for r in records if r.get('score') is not None and math.isfinite(r['score'])
                and r['classification'] in {'NO_GRAPHICS_FAILURE','GRAPHICS_OUTPUT'}]
    return sorted(eligible,key=lambda r:(-r['score'],r['id']))[0] if eligible else None


def validate_repeats(scores, oracle):
    measured = [s for s in scores if s is not None and math.isfinite(s)]
    spread = max(measured)-min(measured) if measured else None
    return {'scores':scores, 'spread':spread, 'mean':statistics.mean(measured) if measured else None,
            'reliable_success':len(measured)>=3 and len(measured)==len(scores)
            and min(measured)>=oracle['threshold'] and spread<=oracle['max_score_spread']}
