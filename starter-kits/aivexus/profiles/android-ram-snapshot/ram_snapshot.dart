import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Explicitly requested one-shot reading. No startup collection, timer or storage.
class RamSnapshotPanel extends StatefulWidget {
  const RamSnapshotPanel({super.key});

  @override
  State<RamSnapshotPanel> createState() => _RamSnapshotPanelState();
}

class _RamSnapshotPanelState extends State<RamSnapshotPanel> {
  static const _channel = MethodChannel('com.aivexus/ram_snapshot');
  static const _copy = <String, List<String>>{
    'it': ['Applicazione pronta', 'Controlla RAM', 'RAM disponibile', 'Nella norma', 'Attenzione', 'Critica', 'Misura non disponibile'],
    'fr': ['Application prête', 'Vérifier la RAM', 'RAM disponible', 'Normale', 'Attention', 'Critique', 'Mesure indisponible'],
    'en': ['Application ready', 'Check RAM', 'Available RAM', 'Normal', 'Warning', 'Critical', 'Reading unavailable'],
    'es': ['Aplicación lista', 'Comprobar RAM', 'RAM disponible', 'Normal', 'Atención', 'Crítica', 'Medición no disponible'],
  };

  bool _busy = false;
  bool _failed = false;
  int? _available;
  int? _total;
  String? _pressure;

  Future<void> _read() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _failed = false;
      _available = null;
      _total = null;
      _pressure = null;
    });
    try {
      final result = await _channel.invokeMapMethod<String, Object?>('read');
      final available = result?['availableMb'];
      final total = result?['totalMb'];
      final pressure = result?['pressure'];
      const validPressures = {'NORMAL', 'WARNING', 'CRITICAL'};
      if (available is! int || total is! int || available < 0 ||
          total <= 0 || available > total ||
          pressure is! String || !validPressures.contains(pressure)) {
        throw const FormatException('Invalid native RAM response');
      }
      if (!mounted) return;
      setState(() {
        _available = available;
        _total = total;
        _pressure = pressure;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _failed = true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final language = Localizations.localeOf(context).languageCode;
    final labels = _copy[language] ?? _copy['en']!;
    final pressureIndex = switch (_pressure) {
      'NORMAL' => 3,
      'WARNING' => 4,
      'CRITICAL' => 5,
      _ => null,
    };
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(labels[0]),
        const SizedBox(height: 8),
        ElevatedButton(onPressed: _busy ? null : _read, child: Text(labels[1])),
        if (_busy) const CircularProgressIndicator(),
        if (_failed) Text(labels[6]),
        if (_available != null && _total != null && pressureIndex != null)
          Text('${labels[2]}: $_available / $_total MiB · ${labels[pressureIndex]}'),
      ],
    );
  }
}
