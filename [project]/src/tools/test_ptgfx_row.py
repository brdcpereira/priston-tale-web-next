"""Checks ptgfx_surface.cpp ConvertRow32 against the per-pixel conversion it replaces.
Needs any C++ compiler (c++). Usage: python3 tools/test_ptgfx_row.py"""
import os, re, subprocess, tempfile
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ptgfx', 'ptgfx_surface.cpp')
text = open(SRC, encoding='utf-8', errors='replace').read()
def function(head):
    at = text.index(head)
    return text[at:re.compile(r'^}', re.M).search(text, at).end()] + '\n'
code = '''#include <cstdio>
#include <vector>
typedef unsigned int DWORD; typedef int BOOL;
struct PtFormat { DWORD mask[4]; int shift[4], bits[4]; DWORD ToRGBA( DWORD raw ) const; };
''' + function('static inline DWORD Expand(') + function('DWORD PtFormat::ToRGBA(') + function('static void ConvertRow32(') + '''
int main() {
	std::vector<DWORD> src;
	for ( DWORD i=0; i<256; i++ ) for ( int s=0; s<32; s+=8 ) { src.push_back( i<<s ); src.push_back( ~( i<<s ) ); }
	DWORD r = 1; for ( int i=0; i<1000003; i++ ) { r = r*1664525u + 1013904223u; src.push_back( r ); }
	int w = (int)src.size(), bad = 0; std::vector<DWORD> dst( w );
	DWORD keys[3][2] = { { 0, 0 }, { 0xFF00FF, 0xFF00FF }, { 0x10000000, 0x20000000 } };
	for ( int alpha=0; alpha<2; alpha++ ) for ( int k=-1; k<3; k++ ) {
		PtFormat f = { { 0xFF0000, 0xFF00, 0xFF, alpha ? 0xFF000000 : 0 }, { 16, 8, 0, alpha ? 24 : 0 }, { 8, 8, 8, alpha ? 8 : 0 } };
		DWORD lo = k<0 ? 0 : keys[k][0], hi = k<0 ? 0 : keys[k][1];
		ConvertRow32( src.data(), dst.data(), w, alpha, k>=0, lo, hi );
		for ( int i=0; i<w; i++ ) {
			BOOL keyed = k>=0 && src[i]>=lo && src[i]<=hi;
			DWORD want = keyed ? 0 : f.ToRGBA( src[i] ) | ( k>=0 && !alpha ? 0xFF000000 : 0 );
			if ( dst[i]!=want && bad++<5 ) printf( "FAIL alpha %d key %d: %08x -> %08x, want %08x\\n", alpha, k, src[i], dst[i], want );
		}
	}
	printf( bad ? "%d wrong\\n" : "ok: ConvertRow32 matches the per-pixel conversion\\n", bad );
	return bad!=0;
}
'''
with tempfile.TemporaryDirectory() as d:
    open(d + '/t.cpp', 'w').write(code)
    subprocess.run(['c++', '-O2', '-w', '-o', d + '/t', d + '/t.cpp'], check=True)
    raise SystemExit(subprocess.run([d + '/t']).returncode)
