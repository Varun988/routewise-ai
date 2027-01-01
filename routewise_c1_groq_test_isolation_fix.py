#!/usr/bin/env python3
"""Fix C1 offline classifier test settings isolation; production code untouched."""
from pathlib import Path
import shutil
path=Path('backend/tests/test_milestone6_final_agent_acceptance.py')
if not path.is_file():raise SystemExit('Run from RouteWise repository root')
text=path.read_text(encoding='utf-8')
old="""def test_c1_groq_classifier_validates_reference_and_schema(monkeypatch):
    from routewise.groq_intent import GroqMessageClassifier
    monkeypatch.setenv('ROUTEWISE_GROQ_ENABLED','true')"""
new="""def test_c1_groq_classifier_validates_reference_and_schema(monkeypatch):
    import routewise.groq_intent as groq_intent
    from routewise.groq_intent import GroqMessageClassifier
    # The autouse fixture disables Groq. Override the classifier's imported
    # settings accessor locally; the transport remains a pure offline stub.
    settings=core_config.RouteWiseSettings(_env_file=None).model_copy(
        update={'routewise_groq_enabled':True})
    monkeypatch.setattr(groq_intent,'get_settings',lambda:settings)"""
if text.count(old)!=1:raise SystemExit('Unexpected C1 test contents; no changes made')
updated=text.replace(old,new)
compile(updated,str(path),'exec')
backup=path.with_suffix('.py.before_c1_test_isolation_fix.bak')
if backup.exists():raise SystemExit('Backup exists; no changes made')
shutil.copy2(path,backup)
try:path.write_text(updated,encoding='utf-8')
except Exception:
    shutil.copy2(backup,path)
    raise
print('Updated C1 offline test settings. Backup:',backup)
print('Production code and provider settings unchanged.')
