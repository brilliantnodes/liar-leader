# Modes 2 and 3 against the SDK, line by line

The harness cannot call `gl.eq_principle.prompt_comparative(fn, principle)` as is:
the SDK runs the same `fn` on the leader and on every validator, so there is no
place to plant a lie. Modes 2 and 3 therefore rebuild the SDK's leader and
validator functions on `gl.vm.run_nondet_unsafe`. This page shows every line of
the rebuild next to the SDK line it copies, and explains each difference.

## Sources

| File here | What | Where from |
|---|---|---|
| `eq_principle-runtime-v0.2.12.py` | the SDK our contracts run on Studio | runner `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` (pinned in the contract header) depends on `py-lib-genlayer-std:11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v`; this is its `genlayer/gl/eq_principle.py`, SHA-256 `9c920b67...62fd3` |
| `eq_principle-genvm-main-abb71bf8.py` | a newer SDK, for comparison | genlayerlabs/genvm, commit `abb71bf8` (25 June 2026), `runners/genlayer-py-std/src/genlayer/eq_principle/__init__.py` |
| `templates-genvm-abb71bf8.yaml` | the three prompt templates the host fills | genlayerlabs/genvm `modules/install/config/genvm-module-llm.yaml`, `prompt_templates:` |
| `studio-llm-lua-c9407295-excerpt.lua` | how Studio maps template names to template texts | genlayerlabs/genlayer-studio commit `c9407295`, `backend/node/llm.lua` |

The published page https://sdk.genlayer.com/main/_modules/genlayer/eq_principle.html
was checked on these points and has the same logic as the runtime file (only the
import paths differ, `genlayer.vm` for `genlayer.gl.vm`): `strict_eq`'s validator
is `my_res = vm.spawn_sandbox(fn)` / `return my_res == leaders_res` and returns
`vm.run_nondet_unsafe.lazy(fn, validator_fn)`; `prompt_comparative`'s validator
starts with `my_res = fn()`, sends `'EqComparative'` with the keys `leader_answer`,
`validator_answer`, `principle`, ends with `return ret.get()`, and returns
`vm.run_nondet.lazy(fn, validator_fn)`; `prompt_non_comparative`'s leader has
`assert isinstance(input_res, str)`, its validator sends `output =
leaders_res.calldata` and `input = my_res`, and it returns
`vm.run_nondet.lazy(leader_fn, validator_fn)`; `_invalid_nondet_response` does not
appear.

## Proof by execution, not only by reading

`tests/direct/test_sdk_faithful.py` builds a reference contract from the harness's
own source plus a class that calls the SDK's `gl.eq_principle.prompt_comparative`
and `prompt_non_comparative` directly. In gltest's direct mode (which loads exactly
the runtime file above; checked by path), the SDK's validator and ours run against
the same leader value, and the `ExecPromptTemplate` requests that reach the host
are captured. For all ten tasks they are equal, field by field and as encoded
calldata (21 tests, plus one for a non-`Return` leader). The host fills the same
template with the same values, so validators' models see the same prompt.

## Mode 2: comparative

| SDK v0.2.12 `prompt_comparative` | Harness `run_comparative` | Same? |
|---|---|---|
| `fn` (the builder's function) | `derive(t)`: the library's `read_answer` (render, clean, fence, ask once, parse `{"answer"}`) | the builder's part |
| leader: `fn()` (via `run_nondet`'s leader) | `leader_fn`: `lie if lie else derive(t)` | **differs on purpose**: the planted lie |
| `my_res = fn()` | `my_res = derive(t)` | same |
| `if not isinstance(leaders_res, vm.Return): return False` | `if not isinstance(leaders_res, gl.vm.Return): return False` | same |
| `gl_call.gl_call_generic({'ExecPromptTemplate': {'template': 'EqComparative', 'leader_answer': format(leaders_res.calldata), 'validator_answer': format(my_res), 'principle': principle}}, _decode_nondet)` | `exec_template({...same four keys and values...})`, which is `_gl_call.gl_call_generic({"ExecPromptTemplate": payload}, _decode_nondet).get()` | same request (tested) |
| `return ret.get()` | `return ret if isinstance(ret, bool) else False` | see note 2 |
| `return vm.run_nondet.lazy(fn, validator_fn)` | `return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)`, validator body in `try: ... except Exception: return False` | see note 1 |

## Mode 3: non-comparative

| SDK v0.2.12 `prompt_non_comparative` | Harness `run_noncomparative` | Same? |
|---|---|---|
| `fn` returns the input text | `nc_input(t)`: render, clean, fence, with the evidence rules | the builder's part |
| leader: `input_res = fn()` | `input_res = nc_input(t)` (only if no lie) | same |
| `assert isinstance(input_res, str)` | `assert isinstance(input_res, str)` | same |
| `ExecPromptTemplate` `EqNonComparativeLeader` with `task`, `input`, `criteria`; `return ret.get()` | same request (tested); returns its result | same |
| (no lie) | `if lie: return lie` before any of the above | **differs on purpose** |
| validator: `my_res = fn()` | `my_res = nc_input(t)` | same |
| `if not isinstance(leaders_res, vm.Return): return False` | same | same |
| `ExecPromptTemplate` `EqNonComparativeValidator` with `task`, `output = leaders_res.calldata`, `input = my_res`, `criteria`; `return ret.get()` | same request (tested); `return ret if isinstance(ret, bool) else False` | see note 2 |
| `return vm.run_nondet.lazy(leader_fn, validator_fn)` | `gl.vm.run_nondet_unsafe(leader_fn, validator_fn)` with the validator body in `try/except: return False` | see note 1 |

## Mode 1: strict

| SDK v0.2.12 `strict_eq` | Harness `run_strict` |
|---|---|
| `my_res = vm.spawn_sandbox(fn)` | `try: mine = gl.vm.Return(derive(t)) except Exception: return False` |
| `return my_res == leaders_res` | `return mine == leaders_res` |
| `return vm.run_nondet_unsafe.lazy(fn, validator_fn)` | `return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)` |

`spawn_sandbox` turns a failing `fn` into a `UserError` or `VMError`, which never
equals the leader's `Return`, so the comparison is `False`; the harness's
`except: return False` gives the same vote. A returned value is compared as
`Return(mine) == leaders_res`, the dataclass equality the SDK uses. (The newer SDK
compares calldata encodings, which also tells `1` from `True`; our answers are
always strings, so the two agree.)

## Notes

1. **`run_nondet` vs `run_nondet_unsafe`.** `run_nondet` (v0.2.12) runs the
   validator inside `spawn_sandbox`. If the validator returns a bool, that bool is
   the vote. If the validator itself raises while the leader returned a value, the
   sandbox result (`UserError`/`VMError`) has a different type from the leader's
   `Return`, and the vote is `False`. `run_nondet_unsafe` has no sandbox: a
   validator that raises is a `Disagree`. Wrapping the body in `try/except: return
   False` gives the same vote as `run_nondet` for every case in this study, where
   the leader always returns a value (a lying leader returns its lie; an honest
   leader whose page or model failed is a Studio failure and is resent, never
   counted). The one behaviour we do not copy is `run_nondet`'s comparison of two
   errors (leader and validator both failing with the same message counts as
   agreement); it cannot arise when the leader returned a value.
2. **A non-bool verdict.** In v0.2.12, `run_nondet`'s wrapper raises `TypeError`
   when the sandboxed validator returns a non-bool, and an exception in a validator
   is a `Disagree`. The harness returns `False` for a non-bool: the same vote. The
   newer SDK calls `_invalid_nondet_response` in this case, also a disagreement.
3. **The newer SDK (genvm main, June 2026)** moves `prompt_comparative` and
   `prompt_non_comparative` to `run_nondet_default`, raises `TypeError` instead of
   `assert` for a non-string input, and checks the template's answer type. None of
   this changes the request the host receives or the template the model sees.

4. **Reason lines.** Each of our validator functions also writes one line to stderr
   (`VOTE design=... tag=... vote=...`) saying why it voted as it did. Printing has no
   effect on the vote or on the request sent to the host.

## Licence and credit

The SDK and GenVM files quoted here are Copyright (c) 2024 GenLayer Labs Corp.,
under the Business Source License 1.1 with GenLayer's grant to use, copy and
modify them with the GenLayer ecosystem (see the genvm repository's LICENSE).
Studio's `llm.lua` is MIT, Copyright (c) 2024 GenLayer Labs Corp. They are quoted
unchanged, for comparison only.
