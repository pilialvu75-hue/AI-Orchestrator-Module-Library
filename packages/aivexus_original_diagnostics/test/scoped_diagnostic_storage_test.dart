import 'dart:io';
import 'package:aivexus_original_diagnostics/aivexus_original_diagnostics.dart';
import 'package:aivexus_original_diagnostics/core/runtime/inference/runtime_crash_log_sink.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';

class ScopedTestPaths extends PathProviderPlatform {
  ScopedTestPaths(this.documents, this.support);
  final String documents, support;

  @override
  Future<String?> getApplicationDocumentsPath() async => documents;
  @override
  Future<String?> getApplicationSupportPath() async => support;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('explicit scope reads and clears only application support namespace', () async {
    final root = await Directory.systemTemp.createTemp('diag-scope-');
    final previous = PathProviderPlatform.instance;
    final documents = await Directory('${root.path}/Documents').create();
    final support = await Directory('${root.path}/Support').create();
    final legacy = await File('${documents.path}/runtime_crash_log.txt')
        .writeAsString('SYNTHETIC_LEGACY_LOG');
    final other = File('${support.path}/diagnostics/other-app/runtime_crash_log.txt');
    await other.create(recursive: true);
    await other.writeAsString('SYNTHETIC_OTHER_APP_LOG');
    PathProviderPlatform.instance = ScopedTestPaths(documents.path, support.path);
    final diagnostics = AivexusDiagnostics.instance;
    try {
      await expectLater(diagnostics.initialize(applicationNamespace: '../other-app'),
          throwsArgumentError);
      await expectLater(diagnostics.initialize(applicationNamespace: 'coder\n'),
          throwsArgumentError);
      await diagnostics.initialize(applicationNamespace: 'aivexus-ai-coder');
      expect(diagnostics.persistenceReady, isTrue);
      final file = File('${support.path}/diagnostics/aivexus-ai-coder/runtime_crash_log.txt');
      expect(file.existsSync(), isTrue);
      expect(FileSystemEntity.identicalSync(RuntimeCrashLogSink.instance.filePath!, file.path), isTrue);
      diagnostics.record(DiagnosticComponent.updater, DiagnosticEvent.failed, elapsedMs: 42);
      final preview = DiagnosticReport.fromSafeHistory(await diagnostics.readSafeHistory()).json;
      expect(preview, contains('"elapsed_ms":42'));
      expect(preview, isNot(contains('SYNTHETIC_LEGACY_LOG')));
      expect(preview, isNot(contains('SYNTHETIC_OTHER_APP_LOG')));
      // Process-local namespace is immutable; neither legacy fallback nor a
      // second app may silently replace the selected store.
      await expectLater(diagnostics.initialize(), throwsStateError);
      await expectLater(diagnostics.initialize(applicationNamespace: 'other-app'), throwsStateError);
      await diagnostics.clear();
      expect(await file.readAsString(), isEmpty);
      expect(await legacy.readAsString(), 'SYNTHETIC_LEGACY_LOG');
      expect(await other.readAsString(), 'SYNTHETIC_OTHER_APP_LOG');
      // A file replaced by a directory is not a valid scoped file. No
      // fallback, no append/clear on the colliding object.
      await file.delete();
      await Directory(file.path).create();
      expect(diagnostics.persistenceReady, isFalse);
      diagnostics.record(DiagnosticComponent.application, DiagnosticEvent.failed);
      await expectLater(diagnostics.readSafeHistory(), throwsStateError);
      await expectLater(diagnostics.clear(), throwsStateError);
      expect(Directory(file.path).existsSync(), isTrue);
      await diagnostics.initialize(applicationNamespace: 'aivexus-ai-coder');
      expect(diagnostics.persistenceReady, isFalse);
      expect(await legacy.readAsString(), 'SYNTHETIC_LEGACY_LOG');
      expect(await other.readAsString(), 'SYNTHETIC_OTHER_APP_LOG');
    } finally {
      PathProviderPlatform.instance = previous;
      await root.delete(recursive: true);
    }
  });
}
