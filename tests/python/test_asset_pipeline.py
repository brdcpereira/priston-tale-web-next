import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'assets-pipeline'))
import convert_assets as ca  # noqa: E402


def have_tool(name):
    return shutil.which(name) is not None


def encrypt_tga(header):
    assert len(header) == 18
    return b'G8' + bytes((header[i] + i * i) & 0xFF for i in range(2, 18))


def encrypt_bmp(header):
    assert len(header) == 14 and header[:2] == b'BM'
    return b'A8' + bytes((header[i] + i * i) & 0xFF for i in range(2, 14))


class AssetPipelineUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='pt-assets-test-')
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_human_bytes(self):
        self.assertEqual(ca.human_bytes(0), '0 B')
        self.assertEqual(ca.human_bytes(1023), '1023 B')
        self.assertEqual(ca.human_bytes(1024), '1.0 KB')
        self.assertEqual(ca.human_bytes(5 * 1024 * 1024), '5.0 MB')

    def test_inventory_groups_by_extension_case_insensitively(self):
        (self.root / 'sub').mkdir()
        (self.root / 'a.tga').write_bytes(b'x' * 10)
        (self.root / 'sub' / 'b.TGA').write_bytes(b'y' * 20)
        (self.root / 'c.wav').write_bytes(b'z' * 5)
        (self.root / 'd.txt').write_bytes(b'1' * 7)
        inv = ca.inventory(self.root)
        self.assertEqual(inv['.tga'], {'count': 2, 'bytes': 30})
        self.assertEqual(inv['.wav'], {'count': 1, 'bytes': 5})
        self.assertEqual(inv['.txt'], {'count': 1, 'bytes': 7})
        filtered = ca.inventory(self.root, extensions=['.TGA'])
        self.assertEqual(filtered, {'.tga': {'count': 2, 'bytes': 30}})

    def test_decrypt_tga_header(self):
        header = b'\x00\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x08\x00\x08\x20\x08'
        enc = encrypt_tga(header) + b'pixels'
        dec = ca.decrypt_tga_header(enc)
        self.assertEqual(dec[:18], header)
        self.assertEqual(dec[18:], b'pixels')
        plain = b'\x00\x00' + header[2:]
        self.assertEqual(ca.decrypt_tga_header(plain), plain)

    def test_decrypt_bmp_header(self):
        header = b'BM' + (70).to_bytes(4, 'little') + b'\x00\x00\x00\x00' + (54).to_bytes(4, 'little')
        enc = encrypt_bmp(header) + b'dibdata'
        dec = ca.decrypt_bmp_header(enc)
        self.assertEqual(dec[:14], header)
        self.assertEqual(dec[14:], b'dibdata')
        plain = b'BM' + header[2:]
        self.assertEqual(ca.decrypt_bmp_header(plain), plain)

    def test_decrypt_media_file_normalizes_scrambled_bmp(self):
        data = self.root / 'src.bmp'
        original = encrypt_bmp(b'BM' + b'\x01' * 12) + b'payload'
        data.write_bytes(original)
        dst = self.root / 'out' / 'clean.bmp'
        ca.decrypt_media_file(data, dst)
        self.assertEqual(dst.read_bytes()[:14], b'BM' + b'\x01' * 12)
        plain = self.root / 'plain.bmp'
        plain.write_bytes(b'BM' + b'\x02' * 12)
        dst2 = self.root / 'out' / 'plain-copy.bmp'
        ca.decrypt_media_file(plain, dst2)
        self.assertEqual(dst2.read_bytes(), plain.read_bytes())

    def test_is_scrambled(self):
        for name, data, expected in [
            ('g8.tga', b'G8' + b'\x00' * 16, True),
            ('a8.bmp', b'A8' + b'\x00' * 16, True),
            ('plain.tga', b'\x00\x00' + b'\x00' * 16, False),
            ('plain.bmp', b'BM' + b'\x00' * 16, False),
        ]:
            path = self.root / name
            path.write_bytes(data)
            self.assertEqual(ca.is_scrambled(path), expected)

    def test_parse_identify_output(self):
        self.assertEqual(ca.parse_identify_output('2048 2048 srgba TGA\n'),
                         {'width': 2048, 'height': 2048, 'channels': 'srgba', 'format': 'tga', 'alpha': True})
        self.assertEqual(ca.parse_identify_output('1920 1280 srgb BMP3\n'),
                         {'width': 1920, 'height': 1280, 'channels': 'srgb', 'format': 'bmp3', 'alpha': False})
        self.assertTrue(ca.parse_identify_output('8 8 gray alpha PNG\n')['alpha'])
        with self.assertRaises(ValueError):
            ca.parse_identify_output('bad')

    def test_parse_ffprobe_output(self):
        obj = {'streams': [{'codec_name': 'pcm_s16le', 'sample_rate': '22050', 'channels': 1}],
               'format': {'duration': '1.5', 'bit_rate': '352800'}}
        self.assertEqual(ca.parse_ffprobe_output(obj),
                         {'codec': 'pcm_s16le', 'sample_rate': 22050, 'channels': 1,
                          'duration': 1.5, 'bit_rate': 352800})
        self.assertEqual(ca.parse_ffprobe_output({}),
                         {'codec': None, 'sample_rate': None, 'channels': None, 'duration': None})

    def test_select_samples_picks_largest_per_extension(self):
        (self.root / 'data').mkdir()
        (self.root / 'data' / 'small.tga').write_bytes(b'a')
        (self.root / 'data' / 'big.TGA').write_bytes(b'b' * 50)
        (self.root / 'data' / 'small.smd').write_bytes(b'c' * 5)
        (self.root / 'data' / 'big.smd').write_bytes(b'd' * 20)
        samples = ca.select_samples(self.root / 'data', extensions={'.tga', '.smd'})
        self.assertEqual([Path(p).name for p in samples['.tga']], ['big.TGA'])
        self.assertEqual([Path(p).name for p in samples['.smd']], ['big.smd'])
        top2 = ca.select_samples(self.root / 'data', per_ext=2, extensions={'.smd'})
        self.assertEqual([Path(p).name for p in top2['.smd']], ['big.smd', 'small.smd'])

    def test_brotli_roundtrip_and_compress_file(self):
        try:
            ca._brotli_lib('brotlienc')
            ca._brotli_lib('brotlidec')
        except ca.ToolUnavailable:
            self.skipTest('brotli library unavailable')
        data = b'hello world ' * 2000 + bytes(range(256))
        packed = ca.brotli_compress_bytes(data, quality=6)
        self.assertLess(len(packed), len(data))
        self.assertEqual(ca.brotli_decompress_bytes(packed, len(data)), data)
        self.assertEqual(ca.brotli_compress_bytes(data, quality=6), packed)
        with self.assertRaises(ValueError):
            ca.brotli_compress_bytes(b'abc', quality=12)
        with self.assertRaises(ValueError):
            ca.brotli_compress_bytes(b'abc', lgwin=9)
        src = self.root / 'text.smd'
        src.write_bytes(data)
        dst = self.root / 'out.br'
        info = ca.compress_file(src, dst, quality=6)
        self.assertTrue(info['written'])
        self.assertEqual(ca.brotli_decompress_bytes(dst.read_bytes(), len(data)), data)
        random_src = self.root / 'random.bin'
        random_src.write_bytes(os.urandom(4096))
        random_dst = self.root / 'random.br'
        info2 = ca.compress_file(random_src, random_dst, quality=6, only_if_smaller=True)
        if info2['dst_bytes'] >= info2['src_bytes']:
            self.assertFalse(info2['written'])
            self.assertFalse(random_dst.exists())

    def test_precompress_tree_filters_and_reports(self):
        try:
            ca._brotli_lib('brotlienc')
        except ca.ToolUnavailable:
            self.skipTest('brotli library unavailable')
        src = self.root / 'data'
        (src / 'sub').mkdir(parents=True)
        (src / 'a.smd').write_bytes(b'abc' * 5000)
        (src / 'sub' / 'b.smb').write_bytes(b'xyz' * 5000)
        (src / 'skip.tga').write_bytes(b'q' * 100)
        out = self.root / 'out'
        report = ca.precompress_tree(src, out, extensions={'.smd', '.smb'}, quality=5, workers=2)
        self.assertEqual(report['files'], 2)
        self.assertEqual(report['written'], 2)
        self.assertTrue((out / 'a.smd.br').exists())
        self.assertTrue((out / 'sub' / 'b.smb.br').exists())
        self.assertFalse((out / 'skip.tga.br').exists())
        rels = [item['rel'] for item in report['results']]
        self.assertEqual(rels, sorted(rels))
        self.assertLess(report['ratio'], 1)

    @unittest.skipUnless(have_tool('convert') and have_tool('identify'), 'ImageMagick required')
    def test_convert_image_webp_jpeg_and_scrambled_header(self):
        bmp = self.root / 'red.bmp'
        ca.run_cmd([ca.tool_path('convert'), '-size', '16x16', 'xc:red', str(bmp)])
        info = ca.probe_image(bmp)
        self.assertEqual((info['width'], info['height'], info['alpha']), (16, 16, False))
        webp = self.root / 'red.webp'
        res = ca.convert_image(bmp, webp, 'webp', quality=80)
        self.assertTrue(webp.exists())
        self.assertEqual(webp.read_bytes()[:4], b'RIFF')
        self.assertEqual(webp.read_bytes()[8:12], b'WEBP')
        winfo = ca.probe_image(webp)
        self.assertEqual((winfo['width'], winfo['height'], winfo['format']), (16, 16, 'webp'))
        self.assertEqual(res['src_bytes'], bmp.stat().st_size)
        jpg = self.root / 'red.jpg'
        ca.convert_image(bmp, jpg, 'jpg', quality=90)
        self.assertEqual(jpg.read_bytes()[:2], b'\xff\xd8')
        self.assertEqual(ca.probe_image(jpg)['format'], 'jpeg')
        scrambled = self.root / 'scrambled.bmp'
        raw = bmp.read_bytes()
        scrambled.write_bytes(encrypt_bmp(raw[:14]) + raw[14:])
        self.assertEqual(ca.probe_image(ca.decrypt_media_file(scrambled, self.root / 'clean.bmp'))['width'], 16)
        webp2 = self.root / 'scrambled.webp'
        ca.convert_image(scrambled, webp2, 'webp', quality=80)
        self.assertEqual(ca.probe_image(webp2)['width'], 16)
        with self.assertRaises(ValueError):
            ca.convert_image(bmp, self.root / 'x.png', 'png')

    @unittest.skipUnless(have_tool('convert') and have_tool('identify'), 'ImageMagick required')
    def test_convert_image_preserves_alpha_in_webp(self):
        tga = self.root / 'alpha.tga'
        ca.run_cmd([ca.tool_path('convert'), '-size', '16x16', 'xc:none', '-fill', 'rgba(255,0,0,0.5)',
                    '-draw', 'rectangle 0,0 15,15', str(tga)])
        self.assertTrue(ca.probe_image(tga)['alpha'])
        webp = self.root / 'alpha.webp'
        ca.convert_image(tga, webp, 'webp', lossless=True)
        self.assertTrue(ca.probe_image(webp)['alpha'])

    @unittest.skipUnless(have_tool('ffmpeg') and have_tool('ffprobe'), 'FFmpeg required')
    def test_convert_audio_to_opus(self):
        wav = self.root / 'tone.wav'
        ca.run_cmd([ca.tool_path('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y', '-f', 'lavfi',
                    '-i', 'sine=frequency=440:duration=0.2', '-ac', '2', '-ar', '44100', str(wav)])
        before = ca.probe_audio(wav)
        self.assertEqual(before['codec'], 'pcm_s16le')
        self.assertEqual(before['channels'], 2)
        opus = self.root / 'tone.opus'
        res = ca.convert_audio(wav, opus, 'libopus', bitrate='48k')
        after = ca.probe_audio(opus)
        self.assertEqual(after['codec'], 'opus')
        self.assertAlmostEqual(after['duration'], 0.2, delta=0.1)
        self.assertGreater(res['dst_bytes'], 0)
        self.assertLess(res['dst_bytes'], res['src_bytes'])

    @unittest.skipUnless(have_tool('convert') and have_tool('identify') and have_tool('ffmpeg')
                         and have_tool('ffprobe'), 'ImageMagick and FFmpeg required')
    def test_run_poc_end_to_end(self):
        try:
            ca._brotli_lib('brotlienc')
        except ca.ToolUnavailable:
            self.skipTest('brotli library unavailable')
        data = self.root / 'data'
        (data / 'img').mkdir(parents=True)
        (data / 'snd').mkdir()
        (data / 'mesh').mkdir()
        ca.run_cmd([ca.tool_path('convert'), '-size', '12x12', 'xc:blue', str(data / 'img' / 'opaque.bmp')])
        ca.run_cmd([ca.tool_path('convert'), '-size', '12x12', 'xc:none', '-fill', 'rgba(0,255,0,0.5)',
                    '-draw', 'rectangle 0,0 11,11', str(data / 'img' / 'alpha.tga')])
        ca.run_cmd([ca.tool_path('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-y', '-f', 'lavfi',
                    '-i', 'sine=frequency=440:duration=0.15', str(data / 'snd' / 'tone.wav')])
        (data / 'mesh' / 'm.smd').write_bytes(b'mesh' * 4000)
        manifest = self.root / 'data_manifest.txt'
        manifest.write_text('a b c\n' * 500, encoding='utf-8')
        out = self.root / 'poc'
        report = ca.run_poc(data, out, image_quality=80, opus_bitrate='48k', brotli_quality=5,
                            extra_files=[manifest])
        self.assertTrue((out / 'report.json').exists())
        kinds = sorted(entry['kind'] for entry in report['entries'])
        self.assertEqual(kinds, ['audio', 'brotli', 'brotli', 'image', 'image'])
        img_entries = {entry['rel']: entry for entry in report['entries'] if entry['kind'] == 'image'}
        self.assertIsNotNone(img_entries['img/opaque.bmp']['jpg_compatible'])
        self.assertIsNone(img_entries['img/alpha.tga']['jpg_compatible'])
        for entry in report['entries']:
            if entry['kind'] == 'image':
                self.assertTrue(Path(entry['webp']['dst']).exists())
                self.assertEqual(entry['webp']['info']['format'], 'webp')
            elif entry['kind'] == 'audio':
                self.assertEqual(entry['opus']['info']['codec'], 'opus')
            else:
                self.assertTrue(entry['verified'])
                self.assertTrue(Path(entry['dst']).exists())

    def test_cli_inventory_json(self):
        (self.root / 'a.smd').write_bytes(b'123')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ca.main(['inventory', str(self.root), '--json'])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue()), {'.smd': {'count': 1, 'bytes': 3}})

    def test_tool_path_missing(self):
        old = os.environ.get('PATH')
        try:
            os.environ['PATH'] = ''
            with self.assertRaises(ca.ToolUnavailable):
                ca.tool_path('definitely-not-a-tool-xyz')
        finally:
            os.environ['PATH'] = old or ''


if __name__ == '__main__':
    unittest.main()
