import sys, os, runpy, coverage
src=[a for a in sys.argv[1:] if a.endswith('.zap')]
name=('fail:' if '/fail/' in src[0] else 'pass:')+os.path.basename(os.path.dirname(src[0])) if src else 'cli'
cov=coverage.Coverage(data_file='/tmp/claude-1000/-home-dusan-src-ZAP-compiler/1618cf2c-b1d2-430d-b90e-a19b4def5735/scratchpad/cov2/data', data_suffix=True, branch=True, source=['/tmp/claude-1000/-home-dusan-src-ZAP-compiler/1618cf2c-b1d2-430d-b90e-a19b4def5735/scratchpad/covsrc'], omit=['*/generated_tests/*','*/tests/*'], context=name, config_file=False)
sys.path.insert(0,'/tmp/claude-1000/-home-dusan-src-ZAP-compiler/1618cf2c-b1d2-430d-b90e-a19b4def5735/scratchpad/covsrc'); sys.argv=['compiler.py']+sys.argv[1:]
cov.start()
try: runpy.run_path('compiler.py', run_name='__main__')
finally: cov.stop(); cov.save()
