import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// Disk-backed persistence for [RuntimeEventLog] entries.
///
/// [RuntimeEventLog] on its own only keeps entries in memory.
/// If the app process is killed by a native crash — for example
/// a SIGSEGV inside a native runtime — the in-memory buffer dies
/// with the process.
///
/// This sink appends every log line to a plain text file on disk,
/// synchronously and with an immediate flush, so the events written
/// immediately before a native crash remain available on the next
/// application launch.
///
/// This is diagnostic infrastructure only: every method deliberately
/// fails safe. A logging problem must never crash the application.
class RuntimeCrashLogSink {
  RuntimeCrashLogSink._();

  /// Singleton instance shared across the app.
  static final RuntimeCrashLogSink instance =
      RuntimeCrashLogSink._();

  static const String _fileName =
      'runtime_crash_log.txt';

  /// Safety cap for the persistent forensic log.
  ///
  /// 1 MB is intentionally enough for many hundreds/thousands of
  /// diagnostic events while remaining practical to inspect on a
  /// mobile device.
  ///
  /// When this threshold is exceeded, the oldest half of the log is
  /// discarded and the most recent half is kept.
  static const int _maxFileBytes =
      1 * 1024 * 1024;

  File? _file;

  bool _ready = false;

  bool _initFailed = false;

  // Once selected, the process must not switch between legacy and a scoped
  // store, or between two application scopes.
  String? _scope;
  bool get persistenceReady {
    final file = _file;
    return _ready && file != null && _safeScopedFile(file);
  }

  bool get _isScoped => _scope?.startsWith('app:') ?? false;

  bool _safeScopedFile(File file) {
    if (!_isScoped) return true;
    try {
      return FileSystemEntity.typeSync(file.path, followLinks: false) ==
          FileSystemEntityType.file &&
          FileSystemEntity.typeSync(file.parent.path, followLinks: false) ==
          FileSystemEntityType.directory &&
          FileSystemEntity.typeSync(file.parent.parent.path, followLinks: false) ==
          FileSystemEntityType.directory;
    } catch (_) {
      return false;
    }
  }

  /// Prepares the on-disk log file.
  ///
  /// This should be awaited once, as early as possible in main(),
  /// before runtime/inference/voice activity starts.
  Future<void> init({String? applicationNamespace}) async {
    if (applicationNamespace != null &&
        RegExp(r'^[a-z0-9][a-z0-9-]{0,63}$').firstMatch(applicationNamespace)?.end != applicationNamespace.length) {
      throw ArgumentError('Invalid diagnostic application namespace');
    }
    final scope = applicationNamespace == null ? 'legacy' : 'app:$applicationNamespace';
    if (_scope != null && _scope != scope) {
      throw StateError('Diagnostic storage namespace cannot change in this process');
    }
    _scope = scope;
    if (applicationNamespace != null) {
      // A failed scoped reinitialization must not leave a stale file handle.
      _ready = false;
      _file = null;
    }
    try {
      final Directory directory;
      if (applicationNamespace == null) {
        // Preserve the existing legacy Documents path for existing producers.
        directory = await getApplicationDocumentsDirectory();
      } else {
        // Explicit new host: never read/clear the shared legacy Documents log.
        final support = await getApplicationSupportDirectory();
        final root = _scopedDirectory(support, 'diagnostics');
        directory = _scopedDirectory(root, applicationNamespace);
      }

      final file = File(
        '${directory.path}/$_fileName',
      );

      if (applicationNamespace != null) {
        final type = FileSystemEntity.typeSync(file.path, followLinks: false);
        if (type != FileSystemEntityType.notFound && type != FileSystemEntityType.file) {
          throw StateError('Scoped diagnostic log must be a regular file');
        }
      }
      if (!file.existsSync()) {
        file.createSync(
          recursive: true,
        );
      }

      _file = file;

      _ready = true;

      _initFailed = false;

      // An installation upgraded from an older build may already
      // contain the previous multi-megabyte diagnostic file.
      // Apply the new limit immediately instead of waiting for the
      // next append.
      _enforceMaxSizeIfNeeded(
        file,
      );
    } catch (_) {
      _initFailed = true;

      _ready = false;
    }
  }

  // Scope is a fixed host identifier, not a path. Reject existing links
  // or non-directories in the namespace rather than following them.
  static Directory _scopedDirectory(Directory parent, String name) {
    final directory = Directory('${parent.path}${Platform.pathSeparator}$name');
    final type = FileSystemEntity.typeSync(directory.path, followLinks: false);
    if (type == FileSystemEntityType.notFound) {
      directory.createSync(recursive: true);
    } else if (type != FileSystemEntityType.directory) {
      throw StateError('Scoped diagnostic directory unavailable');
    }
    return directory;
  }

  /// Appends [line] synchronously and flushes it immediately.
  ///
  /// Persistence happens before dangerous native calls so the last
  /// forensic marker has the best possible chance of surviving a
  /// process-level crash.
  void append(
    String line,
  ) {
    final file = _file;

    if (!_ready ||
        file == null || !_safeScopedFile(file)) {
      return;
    }

    try {
      file.writeAsStringSync(
        '$line\n',
        mode:
            FileMode.append,
        flush: true,
      );

      _enforceMaxSizeIfNeeded(
        file,
      );
    } catch (_) {
      // Diagnostic persistence is best-effort.
      // Never let a logging error terminate the application.
    }
  }

  void _enforceMaxSizeIfNeeded(
    File file,
  ) {
    try {
      final length =
          file.lengthSync();

      if (length <=
          _maxFileBytes) {
        return;
      }

      final content =
          file.readAsStringSync();

      if (content.isEmpty) {
        return;
      }

      final approximateKeepFrom =
          content.length ~/ 2;

      // Prefer starting from a complete log line instead of cutting
      // through the middle of an event.
      final nextLineBreak =
          content.indexOf(
        '\n',
        approximateKeepFrom,
      );

      final keepFrom =
          nextLineBreak >= 0
              ? nextLineBreak + 1
              : approximateKeepFrom;

      final trimmed =
          content.substring(
        keepFrom,
      );

      file.writeAsStringSync(
        '[LOG_TRUNCATED_TO_LIMIT_BYTES='
        '$_maxFileBytes]\n'
        '$trimmed',
        mode:
            FileMode.write,
        flush: true,
      );
    } catch (_) {
      // Best-effort housekeeping only.
    }
  }

  /// Reads the full persisted log as text.
  ///
  /// Returns a human-readable placeholder rather than throwing when
  /// persistence is unavailable because this text is shown directly
  /// by Debug Lab.
  Future<String> readAsText() async {
    final file = _file;

    if (!_ready ||
        file == null || !_safeScopedFile(file)) {
      if (_isScoped) throw StateError('Scoped diagnostic storage unavailable');
      if (_initFailed) {
        return '(log su disco non disponibile: '
            'inizializzazione fallita)';
      }

      return '(log su disco non ancora inizializzato)';
    }

    try {
      if (!await file.exists()) {
        if (_isScoped) throw StateError('Scoped diagnostic storage unavailable');
        return '(nessun log salvato finora)';
      }

      final content =
          await file.readAsString();

      return content.trim().isEmpty
          ? '(file di log presente ma vuoto)'
          : content;
    } catch (error) {
      if (_isScoped) throw StateError('Scoped diagnostic read unavailable');
      return '(errore durante la lettura del log: '
          '$error)';
    }
  }

  /// Clears the persistent forensic log.
  ///
  /// The file itself is intentionally retained so persistence can
  /// immediately resume without having to recreate the sink.
  Future<void> clear() async {
    final file = _file;

    if (file == null || !_ready && _isScoped || !_safeScopedFile(file)) {
      if (_isScoped) throw StateError('Scoped diagnostic storage unavailable');
      return;
    }

    try {
      if (await file.exists()) {
        await file.writeAsString(
          '',
          mode:
              FileMode.write,
          flush: true,
        );
      } else if (_isScoped) {
        throw StateError('Scoped diagnostic storage unavailable');
      }
    } catch (_) {
      if (_isScoped) throw StateError('Scoped diagnostic clear unavailable');
      // Legacy clearing remains best-effort and must never crash the app.
    }
  }

  /// Absolute path of the persisted log file.
  ///
  /// Intended only for diagnostics/display purposes.
  String? get filePath =>
      _file?.path;
}
