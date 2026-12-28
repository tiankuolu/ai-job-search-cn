# Resume Matcher

The ATS scoring and keyword matching routines under jobsearch_agents/delivery/resume_matcher derive from srbhr/Resume-Matcher at commit [959e4587](https://github.com/srbhr/Resume-Matcher/commit/959e4587). The vendored copy includes the [upstream Apache License 2.0](../../jobsearch_agents/delivery/resume_matcher/LICENSE). The integration adds support for Chinese resume dates, unscorable dimensions and the existing ASu template.

The Sign in with ChatGPT auth, inference and credential encryption modules under jobsearch_agents/runtime/siwc also derive from the same release. Local changes bind credential storage to the workbench and adapt provider responses to the shared model client.

The tailoring flow adapts the same commit's `_improve_preview_flow` in `apps/backend/app/routers/resumes.py`, the scoring and selection in `bullet_scoring.py` and `bullet_selector.py`, and the verified skill targets and exact-original diff guards in `improver.py`. The copied bullet-selection routines live in `jobsearch_agents/delivery/resume_matcher/bullet_selector.py`. The local adapter uses the candidate's indexed facts as master material and produces the existing ASu draft format.
