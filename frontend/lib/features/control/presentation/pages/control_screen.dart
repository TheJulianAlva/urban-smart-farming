import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:urban_smart_farming/core/di/di_container.dart';
import 'package:urban_smart_farming/features/control/presentation/bloc/control_bloc.dart';
import 'package:urban_smart_farming/features/control/presentation/bloc/control_event.dart';
import 'package:urban_smart_farming/features/control/presentation/bloc/control_state.dart';
import 'package:urban_smart_farming/features/crops/presentation/widgets/virtual_pot.dart';

/// Pantalla de control para un cultivo específico (S-03)
/// Permite control manual/automático de actuadores
class ControlScreen extends StatelessWidget {
  final String cropId;

  const ControlScreen({required this.cropId, super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create: (_) => getIt<ControlBloc>(param1: cropId)..add(const LoadControlData()),
      child: Scaffold(
        body: BlocConsumer<ControlBloc, ControlState>(
          listener: (context, state) {
            if (state is ControlError) {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text(state.message),
                  backgroundColor: Colors.red,
                ),
              );
            }
          },
          builder: (context, state) {
            if (state is ControlLoading || state is ControlInitial) {
              return const Center(child: CircularProgressIndicator());
            }

            if (state is ControlUpdating) {
              return Stack(
                children: [
                  _buildControlContent(context, state),
                  Container(
                    color: Colors.black.withValues(alpha: 0.3),
                    child: Center(
                      child: Card(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const CircularProgressIndicator(),
                              const SizedBox(height: 16),
                              Text(state.action),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              );
            }

            if (state is ControlLoaded) {
              return _buildControlContent(context, state);
            }

            final bloc = context.read<ControlBloc>();
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(state is ControlError ? state.message : 'Error inesperado'),
                  const SizedBox(height: 16),
                  if (bloc.deviceId == null)
                    ConnectVirtualPotButton(
                      cropId: cropId,
                      onConnected: () => bloc.add(const LoadControlData()),
                    ),
                  TextButton(
                    onPressed: () => bloc.add(const LoadControlData()),
                    child: const Text('Reintentar'),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }

  Widget _buildControlContent(BuildContext context, dynamic state) {
    final isLoaded = state is ControlLoaded;
    final isAutomaticMode = isLoaded ? state.isAutomaticMode : true;
    final isPumpOn = isLoaded ? state.isPumpOn : false;
    final isLightOn = isLoaded ? state.isLightOn : false;
    final deviceId = context.read<ControlBloc>().deviceId;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Título
          Text(
            'Control del Cultivo',
            style: Theme.of(
              context,
            ).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          Text(
            'ID: $cropId',
            style: Theme.of(
              context,
            ).textTheme.bodySmall?.copyWith(color: Colors.grey),
          ),
          const SizedBox(height: 24),

          if (deviceId != null) ...[
            SimulatorCard(
              deviceId: deviceId,
              onApplied:
                  () => context.read<ControlBloc>().add(const LoadControlData()),
            ),
            const SizedBox(height: 24),
          ],

          // Modo de Operación
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(
                        isAutomaticMode ? Icons.auto_mode : Icons.touch_app,
                        color: Theme.of(context).colorScheme.primary,
                      ),
                      const SizedBox(width: 12),
                      Text(
                        'Modo de Operación',
                        style: Theme.of(context).textTheme.titleMedium
                            ?.copyWith(fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  SwitchListTile(
                    title: const Text('Modo Automático'),
                    subtitle: Text(
                      isAutomaticMode
                          ? 'El sistema riega e ilumina según el perfil'
                          : 'Control manual habilitado. Ante valores críticos el sistema sigue actuando',
                    ),
                    value: isAutomaticMode,
                    onChanged:
                        isLoaded
                            ? (value) {
                              context.read<ControlBloc>().add(
                                ToggleAutomaticMode(value),
                              );
                            }
                            : null,
                    thumbColor: WidgetStateProperty.resolveWith((states) {
                      if (states.contains(WidgetState.selected)) {
                        return Theme.of(context).colorScheme.primary;
                      }
                      return null;
                    }),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 24),

          // Controles Manuales
          Text(
            'Controles Manuales',
            style: Theme.of(
              context,
            ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          if (isAutomaticMode)
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.orange[50],
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: Colors.orange[200]!),
              ),
              child: Row(
                children: [
                  Icon(Icons.lock, color: Colors.orange[700], size: 20),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      'Desactiva el modo automático para controlar manualmente',
                      style: TextStyle(fontSize: 13, color: Colors.orange[900]),
                    ),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 16),

          // Control de Riego
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                children: [
                  Row(
                    children: [
                      Icon(
                        Icons.water_drop,
                        color: isPumpOn ? Colors.blue : Colors.grey,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Bomba de Riego',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Text(
                              isPumpOn ? 'Activa - Regando' : 'Inactiva',
                              style: Theme.of(
                                context,
                              ).textTheme.bodySmall?.copyWith(
                                color: isPumpOn ? Colors.blue : Colors.grey,
                              ),
                            ),
                          ],
                        ),
                      ),
                      ElevatedButton.icon(
                        onPressed:
                            (!isAutomaticMode && isLoaded)
                                ? () {
                                  context.read<ControlBloc>().add(
                                    TogglePump(!isPumpOn),
                                  );
                                }
                                : null,
                        icon: Icon(isPumpOn ? Icons.stop : Icons.play_arrow),
                        label: Text(isPumpOn ? 'Detener' : 'Regar Ahora'),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: isPumpOn ? Colors.red : Colors.blue,
                          foregroundColor: Colors.white,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),

          // Control de Iluminación
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(
                        Icons.lightbulb,
                        color: isLightOn ? Colors.amber : Colors.grey,
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Iluminación LED',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Text(
                              isLightOn ? 'Encendida' : 'Apagada',
                              style: Theme.of(
                                context,
                              ).textTheme.bodySmall?.copyWith(
                                color: isLightOn ? Colors.amber : Colors.grey,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Switch(
                        value: isLightOn,
                        onChanged:
                            (!isAutomaticMode && isLoaded)
                                ? (value) {
                                  context.read<ControlBloc>().add(
                                    ToggleLight(value),
                                  );
                                }
                                : null,
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
