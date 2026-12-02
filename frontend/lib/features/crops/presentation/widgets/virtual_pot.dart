import 'dart:convert';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:supabase_flutter/supabase_flutter.dart';
import 'package:urban_smart_farming/core/config/app_config.dart';
import 'package:urban_smart_farming/core/di/di_container.dart';
import 'package:urban_smart_farming/features/crops/domain/repositories/crop_repository.dart';

/// Identificador de una maceta virtual. El backend simula todo `SIM-*`.
String newVirtualPotId() {
  final random = Random.secure();
  final hex = List.generate(
    8,
    (_) => random.nextInt(16).toRadixString(16),
  ).join();
  return 'SIM-${hex.toUpperCase()}';
}

/// Vincula una maceta virtual a un cultivo que aún no tiene dispositivo.
class ConnectVirtualPotButton extends StatefulWidget {
  final String cropId;
  final VoidCallback onConnected;

  const ConnectVirtualPotButton({
    required this.cropId,
    required this.onConnected,
    super.key,
  });

  @override
  State<ConnectVirtualPotButton> createState() =>
      _ConnectVirtualPotButtonState();
}

class _ConnectVirtualPotButtonState extends State<ConnectVirtualPotButton> {
  bool _busy = false;

  Future<void> _connect() async {
    setState(() => _busy = true);
    final result = await getIt<CropRepository>().registerDevice(
      cropId: widget.cropId,
      macAddress: newVirtualPotId(),
    );
    if (!mounted) return;
    setState(() => _busy = false);
    result.fold(
      (failure) => ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(failure.message))),
      (_) => widget.onConnected(),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ElevatedButton.icon(
      onPressed: _busy ? null : _connect,
      icon: const Icon(Icons.add_link),
      label: Text(_busy ? 'Conectando...' : 'Conectar maceta virtual'),
    );
  }
}

/// Botones para provocar condiciones en la maceta virtual.
class SimulatorCard extends StatefulWidget {
  final String deviceId;
  final VoidCallback onApplied;

  const SimulatorCard({
    required this.deviceId,
    required this.onApplied,
    super.key,
  });

  @override
  State<SimulatorCard> createState() => _SimulatorCardState();
}

class _SimulatorCardState extends State<SimulatorCard> {
  bool _busy = false;

  Future<void> _apply(String scenario) async {
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    var message = 'Escenario aplicado a la maceta virtual';
    var applied = false;
    try {
      final session = Supabase.instance.client.auth.currentSession;
      final response = await http
          .post(
            Uri.parse(
              '${AppConfig.backendBaseUrl}/api/v1/devices/${widget.deviceId}/simulate',
            ),
            headers: {
              'Authorization': 'Bearer ${session?.accessToken}',
              'Content-Type': 'application/json',
            },
            body: json.encode({'scenario': scenario}),
          )
          .timeout(const Duration(seconds: 15));
      applied = response.statusCode == 204;
      if (!applied) message = 'No se pudo simular (${response.statusCode})';
    } catch (_) {
      message = 'No se pudo conectar con el servidor';
    }
    messenger.showSnackBar(SnackBar(content: Text(message)));
    if (!mounted) return;
    setState(() => _busy = false);
    if (applied) widget.onApplied();
  }

  Widget _button(String label, IconData icon, String scenario) {
    return OutlinedButton.icon(
      onPressed: _busy ? null : () => _apply(scenario),
      icon: Icon(icon, size: 18),
      label: Text(label),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Simulador de maceta',
              style: Theme.of(
                context,
              ).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 4),
            Text(
              'Provoca una condición y observa cómo reacciona el sistema.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _button('Sequía', Icons.water_drop_outlined, 'drought'),
                _button('Poca luz', Icons.nights_stay_outlined, 'low_light'),
                _button('Normal', Icons.restart_alt, 'normal'),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
