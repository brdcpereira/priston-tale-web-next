#!/usr/bin/env python3
"""Asset inventory and open-source conversion PoC for Priston Tale Web.

Uses only open-source tools already available on the system:
- ImageMagick `convert`/`identify` (WebP via libwebp, JPEG via libjpeg-turbo)
- FFmpeg (libwebp, libopus/libvorbis)
- libbrotlienc/libbrotlidec (Brotli, BSD) through ctypes

Engine compatibility notes (current C++/wasm client):
- Textures: uncompressed TGA, BMP (including scrambled "A8"/"G8" headers), JPEG baseline.
- Audio: PCM WAV only. WebP/Opus/KTX2 need client decoder support.
"""
import argparse
import concurrent.futures
import ctypes
import ctypes.util
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

IMAGE_EXTS = {'.tga', '.bmp', '.jpg', '.jpeg'}
AUDIO_EXTS = {'.wav', '.bgm'}
BINARY_EXTS = {'.smd', '.smb', '.inx'}
SUPPORTED_BY_CLIENT = IMAGE_EXTS | {'.wav'}


class ToolUnavailable(RuntimeError):
    pass


def tool_path(name):
    path = shutil.which(name)
    if not path:
        raise ToolUnavailable('missing tool: %s' % name)
    return path


def run_cmd(cmd, timeout=600, check=True):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError('%s failed (%d): %s' % (' '.join(map(str, cmd[:3])), proc.returncode,
                                                   proc.stderr.decode('utf-8', 'replace').strip()))
    return proc


def human_bytes(n):
    value = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if value < 1024 or unit == 'TB':
            return '%.1f %s' % (value, unit) if unit != 'B' else '%d B' % value
        value /= 1024
    return '%d B' % n


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def inventory(root, extensions=None):
    root = Path(root)
    exts = {e.lower() for e in extensions} if extensions else None
    result = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if exts and ext not in exts:
                continue
            path = os.path.join(dirpath, name)
            entry = result.setdefault(ext, {'count': 0, 'bytes': 0})
            entry['count'] += 1
            entry['bytes'] += os.path.getsize(path)
    return dict(sorted(result.items(), key=lambda item: -item[1]['bytes']))


def is_scrambled(path):
    with open(path, 'rb') as fp:
        return fp.read(2) in (b'G8', b'A8')


def decrypt_tga_header(data):
    if len(data) < 18 or data[:2] != b'G8':
        return data
    out = bytearray(data)
    header = bytes((data[i] - i * i) & 0xFF for i in range(2, 18))
    out[:18] = b'\x00\x00' + header
    return bytes(out)


def decrypt_bmp_header(data):
    if len(data) < 14 or data[:2] != b'A8':
        return data
    out = bytearray(data)
    header = bytes((data[i] - i * i) & 0xFF for i in range(2, 14))
    out[:14] = b'BM' + header
    return bytes(out)


def decrypt_media_file(src, dst):
    src, dst = Path(src), Path(dst)
    suffix = src.suffix.lower()
    with open(src, 'rb') as fp:
        head = fp.read(18)
    if suffix == '.tga' and head[:2] == b'G8':
        data = decrypt_tga_header(src.read_bytes())
    elif suffix == '.bmp' and head[:2] == b'A8':
        data = decrypt_bmp_header(src.read_bytes())
    else:
        data = src.read_bytes()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    return dst


@contextmanager
def normalized_source(src):
    src = Path(src)
    if not is_scrambled(src):
        yield src
        return
    with tempfile.TemporaryDirectory(prefix='pt-asset-') as tmp:
        suffix = '.tga' if src.suffix.lower() == '.tga' else '.bmp'
        out = Path(tmp) / ('source' + suffix)
        yield decrypt_media_file(src, out)


def parse_identify_output(text):
    line = text.strip().splitlines()[0].strip() if text and text.strip() else ''
    parts = line.split()
    if len(parts) < 4:
        raise ValueError('unexpected identify output: %r' % text)
    width, height = int(parts[0]), int(parts[1])
    channels = parts[2].lower()
    fmt = parts[3].lower()
    alpha = any(token in channels for token in ('a', 'alpha')) or 'transparent' in channels
    return {'width': width, 'height': height, 'channels': channels, 'format': fmt, 'alpha': alpha}


def probe_image(path):
    proc = run_cmd([tool_path('identify'), '-quiet', '-format', '%w %h %[channels] %m\n', str(path)])
    return parse_identify_output(proc.stdout.decode('utf-8', 'replace'))


def parse_ffprobe_output(obj):
    streams = obj.get('streams') or []
    fmt = obj.get('format') or {}
    stream = streams[0] if streams else {}
    result = {
        'codec': stream.get('codec_name'),
        'sample_rate': int(stream['sample_rate']) if stream.get('sample_rate') else None,
        'channels': int(stream['channels']) if stream.get('channels') else None,
        'duration': float(fmt['duration']) if fmt.get('duration') else None,
    }
    if fmt.get('bit_rate'):
        result['bit_rate'] = int(fmt['bit_rate'])
    return result


def probe_audio(path):
    proc = run_cmd([tool_path('ffprobe'), '-v', 'error', '-show_entries',
                    'format=duration,bit_rate:stream=codec_name,channels,sample_rate',
                    '-of', 'json', str(path)])
    return parse_ffprobe_output(json.loads(proc.stdout.decode('utf-8', 'replace')))


def _result(src, dst):
    src_bytes = os.path.getsize(src)
    dst_bytes = os.path.getsize(dst) if os.path.exists(dst) else 0
    return {'src': str(src), 'dst': str(dst), 'src_bytes': src_bytes, 'dst_bytes': dst_bytes,
            'ratio': (dst_bytes / src_bytes) if src_bytes else None}


def convert_image(src, dst, fmt='webp', quality=80, lossless=False, background='black'):
    fmt = fmt.lower().lstrip('.')
    if fmt == 'jpeg':
        fmt = 'jpg'
    if fmt not in ('webp', 'jpg'):
        raise ValueError('unsupported image format: %s' % fmt)
    dst = Path(dst)
    if dst.suffix.lower() not in ('.webp', '.jpg', '.jpeg'):
        dst = dst.with_suffix('.' + fmt)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with normalized_source(src) as norm:
        if fmt == 'webp':
            cmd = [tool_path('convert'), '-quiet', str(norm), '-strip']
            if lossless:
                cmd += ['-define', 'webp:lossless=true']
            else:
                cmd += ['-quality', str(int(quality))]
            cmd.append(str(dst))
        else:
            cmd = [tool_path('convert'), '-quiet', str(norm), '-strip', '-background', background,
                   '-alpha', 'remove', '-alpha', 'off', '-interlace', 'none',
                   '-quality', str(int(quality)), str(dst)]
        run_cmd(cmd)
    return _result(src, dst)


def convert_audio(src, dst, codec='libopus', bitrate='96k', channels=None, sample_rate=None):
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [tool_path('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-vn',
           '-c:a', codec, '-b:a', str(bitrate)]
    if channels:
        cmd += ['-ac', str(int(channels))]
    if sample_rate:
        cmd += ['-ar', str(int(sample_rate))]
    cmd.append(str(dst))
    run_cmd(cmd)
    return _result(src, dst)


_brotli_libs = {}


def _brotli_lib(name):
    if name not in _brotli_libs:
        candidates = [ctypes.util.find_library(name), 'lib%s.so.1' % name, 'lib%s.so' % name]
        last_error = None
        lib = None
        for candidate in candidates:
            if not candidate:
                continue
            try:
                lib = ctypes.CDLL(candidate)
                break
            except OSError as exc:
                last_error = exc
        if lib is None:
            raise ToolUnavailable('missing Brotli library: %s (%s)' % (name, last_error))
        _brotli_libs[name] = lib
    return _brotli_libs[name]


def brotli_compress_bytes(data, quality=6, lgwin=22, mode=0):
    if not (0 <= quality <= 11):
        raise ValueError('brotli quality out of range: %d' % quality)
    if not (10 <= lgwin <= 24):
        raise ValueError('brotli window out of range: %d' % lgwin)
    lib = _brotli_lib('brotlienc')
    lib.BrotliEncoderMaxCompressedSize.argtypes = [ctypes.c_size_t]
    lib.BrotliEncoderMaxCompressedSize.restype = ctypes.c_size_t
    lib.BrotliEncoderCompress.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_size_t,
                                          ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_char_p]
    lib.BrotliEncoderCompress.restype = ctypes.c_int
    max_size = lib.BrotliEncoderMaxCompressedSize(len(data))
    if max_size == 0:
        max_size = 1
    out = ctypes.create_string_buffer(max_size)
    out_size = ctypes.c_size_t(max_size)
    ok = lib.BrotliEncoderCompress(int(quality), int(lgwin), int(mode), len(data), data,
                                   ctypes.byref(out_size), out)
    if not ok:
        raise RuntimeError('brotli compression failed')
    return out.raw[:out_size.value]


def brotli_decompress_bytes(data, output_size):
    lib = _brotli_lib('brotlidec')
    lib.BrotliDecoderDecompress.argtypes = [ctypes.c_size_t, ctypes.c_char_p,
                                            ctypes.POINTER(ctypes.c_size_t), ctypes.c_char_p]
    lib.BrotliDecoderDecompress.restype = ctypes.c_int
    out = ctypes.create_string_buffer(max(1, int(output_size)))
    out_size = ctypes.c_size_t(max(1, int(output_size)))
    ok = lib.BrotliDecoderDecompress(len(data), data, ctypes.byref(out_size), out)
    if ok != 1:
        raise RuntimeError('brotli decompression failed')
    return out.raw[:out_size.value]


def compress_file(src, dst, quality=6, only_if_smaller=True):
    src, dst = Path(src), Path(dst)
    data = src.read_bytes()
    packed = brotli_compress_bytes(data, quality=quality)
    written = len(packed) < len(data) or not only_if_smaller
    if written:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(packed)
    return {'src': str(src), 'dst': str(dst), 'src_bytes': len(data), 'dst_bytes': len(packed),
            'ratio': (len(packed) / len(data)) if data else None, 'written': written}


def _precompress_one(root, out_root, rel, quality):
    src = Path(root) / rel
    dst = Path(out_root) / (rel + '.br')
    info = compress_file(src, dst, quality=quality)
    info['rel'] = rel
    return info


def precompress_tree(root, out_root, extensions=None, quality=6, min_size=1, workers=1):
    root, out_root = Path(root), Path(out_root)
    exts = {e.lower() for e in extensions} if extensions else None
    rels = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.git'))
        if Path(dirpath).name == 'node_modules':
            continue
        for name in sorted(filenames):
            path = Path(dirpath) / name
            ext = path.suffix.lower()
            if exts and ext not in exts:
                continue
            if path.name.endswith('.br') or path.is_symlink():
                continue
            if path.stat().st_size < min_size:
                continue
            rels.append(str(path.relative_to(root)))
    results = []
    if workers and workers > 1 and rels:
        with concurrent.futures.ThreadPoolExecutor(max_workers=int(workers)) as pool:
            futures = [pool.submit(_precompress_one, root, out_root, rel, quality) for rel in rels]
            for fut in futures:
                results.append(fut.result())
    else:
        for rel in rels:
            results.append(_precompress_one(root, out_root, rel, quality))
    results.sort(key=lambda item: item['rel'])
    src_total = sum(item['src_bytes'] for item in results)
    dst_total = sum(item['dst_bytes'] for item in results if item['written'])
    return {'root': str(root), 'out': str(out_root), 'files': len(results),
            'written': sum(1 for item in results if item['written']),
            'src_bytes': src_total, 'dst_bytes': dst_total,
            'ratio': (dst_total / src_total) if src_total else None, 'results': results}


def select_samples(data_root, per_ext=1, extensions=None):
    data_root = Path(data_root)
    exts = set(extensions) if extensions else {'.tga', '.bmp', '.wav', '.smd', '.smb', '.inx'}
    found = {ext: [] for ext in exts}
    for dirpath, _dirnames, filenames in os.walk(data_root):
        for name in filenames:
            ext = os.path.splitext(name)[1].lower()
            if ext not in found:
                continue
            path = Path(dirpath) / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            found[ext].append((size, str(path)))
    result = {}
    for ext in sorted(found):
        items = sorted(found[ext], key=lambda item: (-item[0], item[1]))
        if items:
            result[ext] = [path for _size, path in items[:per_ext]]
    return result


def _poc_image(src, out_root, rel, image_quality):
    src = Path(src)
    with tempfile.TemporaryDirectory(prefix='pt-poc-img-') as tmp:
        normalized = decrypt_media_file(src, Path(tmp) / ('normalized' + src.suffix.lower()))
        info = probe_image(normalized)
    base = Path(rel).with_suffix('')
    webp_dst = Path(out_root) / 'images' / (base.as_posix() + '.webp')
    webp = convert_image(src, webp_dst, 'webp', quality=image_quality)
    webp_info = probe_image(webp_dst)
    entry = {'kind': 'image', 'src': str(src), 'rel': rel, 'info': info,
             'webp': {**webp, 'info': webp_info}}
    if not info['alpha']:
        jpg_dst = Path(out_root) / 'compatible' / (base.as_posix() + '.jpg')
        jpg = convert_image(src, jpg_dst, 'jpg', quality=90)
        entry['jpg_compatible'] = {**jpg, 'info': probe_image(jpg_dst)}
    else:
        entry['jpg_compatible'] = None
    return entry


def _poc_audio(src, out_root, rel, opus_bitrate):
    src = Path(src)
    dst = Path(out_root) / 'audio' / (Path(rel).with_suffix('').as_posix() + '.opus')
    opus = convert_audio(src, dst, 'libopus', bitrate=opus_bitrate)
    return {'kind': 'audio', 'src': str(src), 'rel': rel,
            'opus': {**opus, 'info': probe_audio(dst)}}


def _poc_brotli(src, out_root, rel, quality, verify=True):
    src = Path(src)
    dst = Path(out_root) / 'brotli' / (rel + '.br')
    info = compress_file(src, dst, quality=quality, only_if_smaller=False)
    if verify:
        original = src.read_bytes()
        decoded = brotli_decompress_bytes(dst.read_bytes(), len(original))
        if hashlib.sha256(decoded).hexdigest() != hashlib.sha256(original).hexdigest():
            raise RuntimeError('brotli round-trip mismatch: %s' % src)
    return {'kind': 'brotli', 'src': str(src), 'rel': rel, **info, 'verified': bool(verify)}


def run_poc(data_root, out_root, image_quality=80, opus_bitrate='96k', brotli_quality=6,
            extra_files=None):
    data_root, out_root = Path(data_root), Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    samples = select_samples(data_root)
    entries = []
    for ext in ('.tga', '.bmp'):
        for path in samples.get(ext, []):
            rel = str(Path(path).relative_to(data_root)).replace('\\', '/')
            entries.append(_poc_image(path, out_root, rel, image_quality))
    for path in samples.get('.wav', []):
        rel = str(Path(path).relative_to(data_root)).replace('\\', '/')
        entries.append(_poc_audio(path, out_root, rel, opus_bitrate))
    for ext in ('.smd', '.smb', '.inx'):
        for path in samples.get(ext, []):
            rel = str(Path(path).relative_to(data_root)).replace('\\', '/')
            entries.append(_poc_brotli(path, out_root, rel, brotli_quality))
    for path in extra_files or []:
        path = Path(path)
        if not path.is_file():
            continue
        entries.append(_poc_brotli(path, out_root, path.name, brotli_quality))
    report = {'data_root': str(data_root), 'out_root': str(out_root),
              'image_quality': image_quality, 'opus_bitrate': opus_bitrate,
              'brotli_quality': brotli_quality, 'entries': entries}
    (out_root / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


def print_inventory(entries):
    for ext, values in entries.items():
        print('%-6s %6d files %10s' % (ext or '(none)', values['count'], human_bytes(values['bytes'])))


def print_poc_report(report):
    for entry in report['entries']:
        kind = entry['kind']
        if kind == 'image':
            src = entry['src']
            info = entry['info']
            webp = entry['webp']
            line = 'IMAGE %s %dx%d %s alpha=%s: %s -> webp %s (%.1f%%)' % (
                entry['rel'], info['width'], info['height'], info['format'], info['alpha'],
                human_bytes(webp['src_bytes']), human_bytes(webp['dst_bytes']), webp['ratio'] * 100)
            jpg = entry.get('jpg_compatible')
            if jpg:
                line += ' | jpg-compatible %s (%.1f%%)' % (human_bytes(jpg['dst_bytes']), jpg['ratio'] * 100)
            print(line)
        elif kind == 'audio':
            opus = entry['opus']
            info = opus['info']
            print('AUDIO %s: %s -> opus %s %.1f%% (%s %s Hz %d ch)' % (
                entry['rel'], human_bytes(opus['src_bytes']), human_bytes(opus['dst_bytes']),
                opus['ratio'] * 100, info.get('codec'), info.get('sample_rate'), info.get('channels') or 0))
        elif kind == 'brotli':
            print('BROTLI %s: %s -> %s (%.1f%%, verified=%s)' % (
                entry['rel'], human_bytes(entry['src_bytes']), human_bytes(entry['dst_bytes']),
                entry['ratio'] * 100, entry['verified']))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Priston Tale Web asset pipeline (open-source tools)')
    sub = parser.add_subparsers(dest='command', required=True)
    p_inv = sub.add_parser('inventory')
    p_inv.add_argument('root')
    p_inv.add_argument('--json', action='store_true')
    p_poc = sub.add_parser('poc')
    p_poc.add_argument('data_root')
    p_poc.add_argument('out_root')
    p_poc.add_argument('--image-quality', type=int, default=80)
    p_poc.add_argument('--opus-bitrate', default='96k')
    p_poc.add_argument('--brotli-quality', type=int, default=6)
    p_poc.add_argument('--extra', action='append', default=[])
    p_pre = sub.add_parser('precompress')
    p_pre.add_argument('root')
    p_pre.add_argument('out_root')
    p_pre.add_argument('--exts', default=', '.join(sorted(BINARY_EXTS)))
    p_pre.add_argument('--quality', type=int, default=6)
    p_pre.add_argument('--min-size', type=int, default=1)
    p_pre.add_argument('--workers', type=int, default=1)
    p_pre.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'inventory':
        data = inventory(args.root)
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            print_inventory(data)
    elif args.command == 'poc':
        report = run_poc(args.data_root, args.out_root, image_quality=args.image_quality,
                         opus_bitrate=args.opus_bitrate, brotli_quality=args.brotli_quality,
                         extra_files=args.extra)
        print_poc_report(report)
    elif args.command == 'precompress':
        exts = [e.strip().lower() for e in args.exts.split(',') if e.strip()]
        report = precompress_tree(args.root, args.out_root, extensions=exts, quality=args.quality,
                                  min_size=args.min_size, workers=args.workers)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print('compressed %d/%d files: %s -> %s (%.1f%%)' % (
                report['written'], report['files'], human_bytes(report['src_bytes']),
                human_bytes(report['dst_bytes']), (report['ratio'] or 0) * 100))
    return 0


if __name__ == '__main__':
    sys.exit(main())
