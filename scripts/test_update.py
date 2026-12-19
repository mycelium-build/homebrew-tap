from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import update


def release(tag, **kwargs):
    return dict(tag_name=tag, draft=kwargs.get('draft', False),
                prerelease=kwargs.get('prerelease', '-rc.' in tag))


class ReleaseTests(unittest.TestCase):
    def test_channels_drafts_flags_and_numeric_order(self):
        releases = [release('v1.2.0-rc.9'), release('v1.2.0-rc.10'),
                    release('v2.0.0-rc.1', draft=True), release('v1.2.0'),
                    release('v3.0.0', prerelease=True), release('v99.0.0-beta.1')]
        self.assertEqual(update.latest(releases, 'preview')['tag_name'], 'v1.2.0-rc.10')
        self.assertEqual(update.latest(releases, 'stable')['tag_name'], 'v1.2.0')

    def test_missing_channel_does_not_fall_back_to_stable(self):
        with self.assertRaises(ValueError):
            update.latest([release('v1.2.0')], 'preview')

    def test_input_cannot_be_a_ref_or_shell_expression(self):
        for tag in ('main', '../v1.0.0', 'v01.0.0', 'v1.0.0-rc.01', 'v1.0.0;echo bad'):
            with self.assertRaises(ValueError):
                update.channel_of(tag)

    def test_asset_identity_digest_and_duplicates(self):
        r = release('v1.2.0')
        arm_asset = dict(
            name='Datalith_1.2.0_aarch64.dmg',
            browser_download_url=f'https://github.com/{update.REPOSITORY}/releases/download/v1.2.0/Datalith_1.2.0_aarch64.dmg',
            digest='sha256:' + 'a' * 64,
        )
        r['assets'] = [arm_asset]
        self.assertEqual(update.asset_for(r), arm_asset)
        with patch.dict(r['assets'][0], browser_download_url='https://example.org/evil.dmg'):
            with self.assertRaises(ValueError):
                update.asset_for(r)
        with patch.dict(r['assets'][0], digest=None):
            with self.assertRaises(ValueError):
                update.asset_for(r)
        r['assets'].append(arm_asset)
        with self.assertRaises(ValueError):
            update.asset_for(r)
        r['assets'] = [dict(
            name='Datalith_1.2.0_x64.dmg',
            browser_download_url=f'https://github.com/{update.REPOSITORY}/releases/download/v1.2.0/Datalith_1.2.0_x64.dmg',
            digest='sha256:' + 'b' * 64,
        )]
        with self.assertRaises(ValueError):
            update.asset_for(r)


class RenderTests(unittest.TestCase):
    sha256 = 'a' * 64

    def test_stable_does_not_link_commands_yet(self):
        rendered = update.render('1.2.3', 'stable', self.sha256, True)
        self.assertIn(f'  sha256 "{self.sha256}"\n', rendered)
        self.assertIn('Datalith_#{version}_aarch64.dmg', rendered)
        self.assertIn('  depends_on arch: :arm64\n  depends_on :macos\n', rendered)
        self.assertNotIn('intel', rendered)
        self.assertNotIn('binary ', rendered)

    def test_commands_are_linked_only_when_bundled(self):
        for channel, product, stem, cli_cmd, app_cmd in (
            ('preview', 'Datalith Preview', 'Datalith.Preview', 'datalith-preview', 'datalith-preview-app'),
        ):
            with self.subTest(channel=channel):
                legacy = update.render('1.2.3', channel, self.sha256, False)
                self.assertIn(f'  sha256 "{self.sha256}"\n', legacy)
                self.assertIn(f'{stem}_#{{version}}_aarch64.dmg', legacy)
                self.assertIn('  depends_on arch: :arm64\n  depends_on :macos\n', legacy)
                self.assertNotIn('intel', legacy)
                self.assertNotIn('binary ', legacy)
                renamed = update.render('1.2.3', channel, self.sha256, True)
                self.assertIn(
                    f'  binary "#{{appdir}}/{product}.app/Contents/MacOS/cli", target: "{cli_cmd}"\n',
                    renamed,
                )
                self.assertIn(
                    f'  binary "#{{appdir}}/{product}.app/Contents/MacOS/{app_cmd}", target: "{app_cmd}"\n',
                    renamed,
                )


class SignatureTests(unittest.TestCase):
    # Trimmed `codesign -dv --verbose=4` output of Contents/MacOS/cli in v1.2.0-rc.2.
    signed = (f'Identifier=cli\nCodeDirectory v=20500 size=240591 flags=0x10000(runtime) hashes=7513+2 location=embedded\n'
              f'Authority=Developer ID Application: Luca Mandrelli ({update.TEAM})\nTeamIdentifier={update.TEAM}')

    def test_accepts_developer_id_with_hardened_runtime(self):
        with patch.object(update, 'run', return_value=self.signed):
            update.check_signature('cli')

    def test_rejects_ad_hoc_other_team_or_no_runtime(self):
        for output in (self.signed.replace('(runtime)', '(none)'),
                       self.signed.replace(update.TEAM, 'ABCDE12345'),
                       'Identifier=cli\nCodeDirectory v=20400 size=1 flags=0x20002(adhoc,linker-signed)\n'
                       'Signature=adhoc\nTeamIdentifier=not set'):
            with self.subTest(output=output), patch.object(update, 'run', return_value=output):
                with self.assertRaises(ValueError):
                    update.check_signature('cli')


class BundleLayoutTests(unittest.TestCase):
    def make_bundle(self, root, product, files):
        app = Path(root) / f'{product}.app'
        macos = app / 'Contents/MacOS'
        macos.mkdir(parents=True)
        for name in files:
            (macos / name).write_bytes(b'macho')
        return app

    def test_accepts_renamed_layout_with_cli_and_legacy_shim(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = self.make_bundle(temporary, 'Datalith Preview', ('datalith-preview-app', 'cli', 'datalith-preview'))
            with patch.object(update, 'run', return_value='arm64'):
                binary, has_cli = update.verify_bundle_executables(
                    app, {'CFBundleExecutable': 'datalith-preview-app'}, 'preview'
                )
            self.assertEqual(binary, app / 'Contents/MacOS/datalith-preview-app')
            self.assertTrue(has_cli)

    def test_accepts_historical_gui_only_layout(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = self.make_bundle(temporary, 'Datalith', ('datalith',))
            with patch.object(update, 'run', return_value='arm64'):
                binary, has_cli = update.verify_bundle_executables(
                    app, {'CFBundleExecutable': 'datalith'}, 'stable'
                )
            self.assertEqual(binary, app / 'Contents/MacOS/datalith')
            self.assertFalse(has_cli)

    def test_rejects_missing_cli_wrong_arch_or_unexpected_executable(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = self.make_bundle(temporary, 'Datalith', ('datalith-app', 'datalith'))
            with patch.object(update, 'run', return_value='arm64'):
                with self.assertRaises(ValueError):
                    update.verify_bundle_executables(app, {'CFBundleExecutable': 'datalith-app'}, 'stable')

            (app / 'Contents/MacOS/cli').write_bytes(b'macho')
            with patch.object(update, 'run', side_effect=['arm64', 'x86_64']):
                with self.assertRaises(ValueError):
                    update.verify_bundle_executables(app, {'CFBundleExecutable': 'datalith-app'}, 'stable')

            with patch.object(update, 'run', return_value='x86_64'):
                with self.assertRaises(ValueError):
                    update.verify_bundle_executables(app, {'CFBundleExecutable': 'datalith-app'}, 'stable')

            with patch.object(update, 'run', return_value='arm64'):
                with self.assertRaises(ValueError):
                    update.verify_bundle_executables(app, {'CFBundleExecutable': 'other'}, 'stable')


if __name__ == '__main__':
    unittest.main()
