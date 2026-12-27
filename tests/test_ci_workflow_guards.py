"""Fork CI contracts for validation, publishing boundaries, and compiler discovery."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


WORKFLOWS = ROOT / '.github/workflows'


def trigger_block(workflow):
    return re.search(r'^on:\n((?:[ \t#].*\n|\n)*)', workflow, re.M).group(1)


def job_blocks(workflow):
    jobs = workflow.split('\njobs:\n', 1)[1]
    parts = re.split(r'^  ([\w-]+):[ \t]*\n', jobs, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


class WorkflowGuardTests(unittest.TestCase):
    def test_fork_does_not_restore_upstream_publishers(self):
        for stem in ('release', 'publish-typescript-sdk'):
            for extension in ('yml', 'yaml'):
                with self.subTest(workflow=f'{stem}.{extension}'):
                    self.assertFalse((WORKFLOWS / f'{stem}.{extension}').exists())

    def test_preview_publication_cannot_run_in_the_fork(self):
        workflow = (WORKFLOWS / 'preview.yml').read_text()
        self.assertEqual(re.findall(r'^  (\w+):', trigger_block(workflow), re.M),
                         ['workflow_dispatch'])
        jobs = job_blocks(workflow)
        self.assertRegex(jobs['publish'],
                         r"(?m)^    if: github\.repository == '1jehuang/jcode' && vars\.JCODE_V1_PREVIEW_ENABLED != 'false'$")
        for name in ('publish-sdk', 'announce'):
            with self.subTest(job=name):
                self.assertRegex(jobs[name], r'(?m)^    needs: publish$')
                # No status override may run the job after its prerequisite is skipped.
                self.assertNotRegex(jobs[name], r'(?m)^    if:')

    def test_hosted_justrust_step_conditions_use_a_boolean_env_flag(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        self.assertNotRegex(workflow, r'(?m)^\s+if: .*secrets\.')
        self.assertIn("JCODE_CI_HAS_JUSTRUST: ${{ secrets.JUSTRUST_API_KEY != '' }}", workflow)
        jobs = job_blocks(workflow)
        hosted_installs = {
            name: block.count('run: bash scripts/install_justrust_hosted_ci.sh')
            for name, block in jobs.items()
            if 'scripts/install_justrust_hosted_ci.sh' in block
        }
        self.assertEqual(hosted_installs, {'quality': 1, 'linux-release': 1})
        for name in hosted_installs:
            self.assertIn("if: ${{ env.JCODE_CI_HAS_JUSTRUST == 'true' }}\n"
                          "        run: bash scripts/install_justrust_hosted_ci.sh", jobs[name])
        linux = workflow.split('\n  linux-release:\n', 1)[1].split('\n  build:\n', 1)[0]
        self.assertIn('runs-on: ubuntu-latest', linux)
        self.assertIn("if: ${{ env.JCODE_CI_HAS_JUSTRUST == 'true' }}", linux)
        self.assertIn("if: ${{ env.JCODE_CI_HAS_JUSTRUST != 'true' }}", linux)
        self.assertIn('bash scripts/justrust_ci_run.sh build --locked --release --target x86_64-unknown-linux-gnu', linux)
        self.assertNotIn('continue-on-error:', linux)
        self.assertNotIn('needs:', linux)
        self.assertNotIn('if:', linux.split('    steps:', 1)[0])
        self.assertNotIn('if:', linux.split('- name: Build Linux release', 1)[1])

    def test_debug_cohorts_share_native_cache_and_do_not_wait_for_linux_release(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        build = workflow.split('\n  build:\n', 1)[1].split('\n  windows-build-test:', 1)[0]
        self.assertIn('runs-on: ${{ matrix.os }}', build)
        self.assertNotIn('needs:', build)
        self.assertNotIn('justrust_ci_run.sh', build)
        self.assertNotIn('JUSTRUST_API_KEY', build)
        self.assertIn('uses: Swatinem/rust-cache@v2\n        with:', build)
        self.assertIn("Install mold linker (Linux)\n        if: runner.os == 'Linux'", build)
        self.assertIn("Build macOS release\n        if: runner.os == 'macOS'", build)
        self.assertIn('"$CARGO_BIN" build --locked --release --target ${{ matrix.target }}', build)
        for cohort in ('Compile integration test binaries',
                       'Check shared hosted agent and reverse-worker isolation', 'Run secret-input pty cohort',
                       'Run browser session liveness', 'Run stdin-forwarding cohort',
                       'Run provider matrix tests', 'Run e2e tests'):
            self.assertIn(f'- name: {cohort}', build)
            step = build.split(f'- name: {cohort}', 1)[1].split('\n      - ', 1)[0]
            self.assertIn('test --locked --target ${{ matrix.target }}', step)
        for suite in ('provider_matrix', 'e2e'):
            self.assertIn(f'--test {suite}\n', build)

    def test_ci_push_pr_and_dispatch_all_validate_the_workflow_commit(self):
        workflow = (WORKFLOWS / 'ci.yml').read_text()
        triggers = trigger_block(workflow)
        self.assertCountEqual(re.findall(r'^  (\w+):', triggers, re.M),
                              ['workflow_dispatch', 'push', 'pull_request'])
        self.assertRegex(triggers, r'(?m)^  workflow_dispatch:[ \t]*$')
        self.assertNotRegex(triggers, r'(?m)^ +inputs:')
        for event in ('push', 'pull_request'):
            self.assertRegex(triggers, rf'(?m)^  {event}:\n    branches: \[main, master, "feature/\*\*"\]$')
        for name, job in job_blocks(workflow).items():
            with self.subTest(job=name):
                self.assertRegex(job, r'(?m)^      - uses: actions/checkout@')
                # Default checkout uses the event SHA. Never substitute a ref or repository.
                self.assertNotRegex(job, r'(?m)^ +(?:ref|repository):')

    def test_nightly_request_preserves_upstream_only_exact_sha_dispatch(self):
        workflow = (WORKFLOWS / 'ci-nightly.yml').read_text()
        self.assertEqual(re.findall(r'^  (\w+):', trigger_block(workflow), re.M), ['schedule'])
        request = job_blocks(workflow)['request']
        self.assertRegex(request,
                         r"(?m)^    if: github\.repository == '1jehuang/jcode' && github\.ref == 'refs/heads/master'$")
        self.assertIn('persist-credentials: false', request)
        self.assertNotRegex(request, r'(?m)^ +ref:')
        self.assertIn('python3 scripts/remote_release.py request-ci --sha "$GITHUB_SHA"', request)
        for path in WORKFLOWS.iterdir():
            if path.suffix in ('.yml', '.yaml') and path.name != 'ci-nightly.yml':
                with self.subTest(path=path.name):
                    self.assertNotIn('remote_release.py request-ci', path.read_text())

    def test_specialized_validation_preserves_fork_trigger_types(self):
        for name, events in {
            'cloud-acceptance': ('schedule', 'workflow_dispatch', 'pull_request'),
            'session-formal-verification': ('schedule', 'workflow_dispatch', 'pull_request'),
            'model-routing-proof': ('workflow_dispatch', 'pull_request', 'push'),
            'release-recovery': ('workflow_dispatch', 'pull_request', 'push'),
            'windows-companion': ('workflow_dispatch', 'pull_request', 'push'),
            'windows-onboarding': ('workflow_dispatch', 'push'),
            'windows-secret-acl': ('workflow_dispatch', 'pull_request', 'push'),
            'windows-transport': ('workflow_dispatch', 'pull_request', 'push'),
        }.items():
            with self.subTest(name=name):
                workflow = (WORKFLOWS / f'{name}.yml').read_text()
                self.assertCountEqual(re.findall(r'^  (\w+):', trigger_block(workflow), re.M), events)

    def test_ci_builds_and_tests_cannot_silently_refresh_the_lockfile(self):
        workflow = (WORKFLOWS / 'ci.yml').read_text()
        command = re.compile(
            r'(?:\bcargo(?: xwin)?|"\$(?:CARGO_BIN|cargo_bin)"|"\$\(rustup which cargo\)"|'
            r'scripts/justrust_ci_run\.sh|\bjustrust) (build|check|test|clippy|metadata|install)\b')
        windows_args = re.compile(r"-CargoArgs @\('(?P<action>build|check|test|clippy)'[,)]")
        actions = set()
        for line in workflow.splitlines():
            if line.lstrip().startswith('#'):
                continue
            match = command.search(line)
            if match:
                with self.subTest(command=line.strip()):
                    args = line[match.end():].split()
                    if '--' in args:
                        args = args[:args.index('--')]
                    self.assertIn('--locked', args)
                actions.add(match.group(1))
            match = windows_args.search(line)
            if match:
                with self.subTest(command=line.strip()):
                    args = line[match.end():].split(", '--',", 1)[0]
                    self.assertRegex(args, r"(?:^|,)\s*'--locked'(?=,|\))")
                actions.add(match.group('action'))
        self.assertEqual(actions, {'build', 'test', 'check', 'clippy', 'metadata', 'install'})
        self.assertIn('git diff --exit-code -- Cargo.lock', job_blocks(workflow)['quality'])

    def test_arm64_release_graph_is_a_mandatory_native_windows_check(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        arm64 = job_blocks(workflow)['windows-arm64-check']
        self.assertIn('runs-on: windows-latest', arm64)
        self.assertIn('arch: amd64_arm64', arm64)
        self.assertIn('targets: aarch64-pc-windows-msvc', arm64)
        self.assertIn('JUSTRUST_TOOLCHAIN: system', arm64)
        self.assertIn('JUSTRUST_DISABLE: "1"', arm64)
        self.assertIn('& justrust check --local --locked -p jcode --bins '
                      '--target aarch64-pc-windows-msvc '
                      '--no-default-features --features pdf', arm64)
        self.assertIn('if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }', arm64)
        self.assertNotIn('continue-on-error:', arm64)
        self.assertNotIn('if:', arm64)

    def test_ci_preserves_native_jobs_and_strict_quality_gates(self):
        workflow = (WORKFLOWS / 'ci.yml').read_text()
        jobs = job_blocks(workflow)
        self.assertLessEqual(
            {'quality', 'release-automation', 'linux-release', 'build', 'windows-build-test',
             'fmt', 'typescript-sdk', 'setup-friction', 'powershell-syntax', 'windows-arm64-check',
             'windows-cross-check'}, jobs.keys())
        quality = jobs['quality']
        header, steps = quality.split('    steps:', 1)
        self.assertNotRegex(header, r'(?m)^    (?:if|needs|continue-on-error):')
        steps = re.split(r'^      - ', steps, flags=re.M)[1:]
        for command in (
                'python3 scripts/check_module_files.py', 'cargo fmt --all -- --check',
                'scripts/justrust_ci_run.sh check --locked --all-targets --all-features',
                'scripts/justrust_ci_run.sh clippy --locked --all-targets --all-features -- -D warnings',
                'cargo metadata --locked --format-version 1', 'git diff --exit-code -- Cargo.lock',
                'scripts/test_check_warning_budget.sh', 'scripts/check_warning_budget.sh',
                'scripts/check_code_size_budget.py', 'scripts/check_test_size_budget.py',
                'scripts/check_panic_budget.py', 'scripts/check_unsafe_budget.py',
                'scripts/check_swallowed_error_budget.py', 'scripts/check_dependency_boundaries.py',
                'scripts/justrust_ci_run.sh test --locked -p jcode-sdk parity',
                'scripts/check_wildcard_reexport_budget.py', 'cargo machete'):
            with self.subTest(gate=command):
                pattern = rf'(?m)^ +(?:run: |bash |python3 )*{re.escape(command)}(?= |$)'
                matching = [step for step in steps if re.search(pattern, step)]
                self.assertTrue(matching, f'missing quality gate: {command}')
                for step in matching:
                    self.assertNotRegex(step, r'(?m)^ +continue-on-error:')
                    conditions = re.findall(r'(?m)^        if: (.*)$', step)
                    self.assertIn(conditions, ([], ['${{ !cancelled() }}']))
        windows = jobs['windows-build-test']
        for step in ('Build release binary', 'Run Windows e2e smoke tests', 'Run Windows lifecycle e2e tests',
                     'Verify built binary launches', 'Run Windows installer lifecycle tests',
                     'Verify installer using local artifact'):
            self.assertIn(f'- name: {step}', windows)

    def test_compiler_lookup_failure_is_not_masked_by_export(self):
        workflow = (ROOT / '.github/workflows/ci.yml').read_text()
        match = re.search(r'^          (RUSTC=.*)\n          (export RUSTC)\n'
                          r'          (CARGO_BIN=.*)\n', workflow, re.MULTILINE)
        self.assertIsNotNone(match, 'compiler discovery must be separate from export')
        fragment = '\n'.join(match.groups()) + '\nprintf should-not-run\n'
        with tempfile.TemporaryDirectory() as temp:
            rustup = Path(temp) / 'rustup'
            rustup.write_text('#!/bin/sh\nexit 17\n')
            rustup.chmod(0o755)
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith('BASH_FUNC_') and key != 'BASH_ENV'}
            env['PATH'] = f'{temp}:{os.environ["PATH"]}'
            result = subprocess.run(['/bin/bash', '-eu', '-c', fragment],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertNotIn('should-not-run', result.stdout)


if __name__ == '__main__':
    unittest.main()
