"""Makes the compressed copies of the game data that web\\serve.py sends to browsers:
<site>/data-gz/<file>.gz for every file of the data folder that gzip makes at least
10% smaller. Run again after the data changes: only new or changed files are done.

Usage: python web\\gzip_data.py <data folder> <site folder>
"""
import gzip, multiprocessing, os, sys


def one(job):
    src, dst = job
    st = os.stat(src)
    if os.path.exists(dst) and int(os.path.getmtime(dst)) == int(st.st_mtime):
        return 0, 0
    with open(src, 'rb') as fp:
        raw = fp.read()
    packed = gzip.compress(raw, 6)
    if len(packed) > len(raw) * 0.9:
        if os.path.exists(dst):
            os.remove(dst)
        return 0, 0
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst + '.tmp', 'wb') as fp:
        fp.write(packed)
    os.utime(dst + '.tmp', ns=(st.st_atime_ns, st.st_mtime_ns))     # web\\serve.py: same time = current
    os.replace(dst + '.tmp', dst)
    return len(raw), len(packed)


def main():
    data, site = sys.argv[1], sys.argv[2]
    jobs = []
    for folder, _, files in os.walk(data):
        for f in files:
            src = os.path.join(folder, f)
            jobs.append((src, os.path.join(site, 'data-gz', os.path.relpath(src, data) + '.gz')))
    with multiprocessing.Pool() as pool:
        done = pool.map(one, jobs, chunksize=16)
    print('%d files, %d compressed: %d MB -> %d MB' % (
        len(jobs), sum(1 for r, _ in done if r), sum(r for r, _ in done) >> 20, sum(p for _, p in done) >> 20))


if __name__ == '__main__':
    main()
