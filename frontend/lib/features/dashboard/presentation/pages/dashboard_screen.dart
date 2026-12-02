import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:urban_smart_farming/core/di/di_container.dart';
import 'package:urban_smart_farming/core/theme/app_theme.dart';
import 'package:urban_smart_farming/core/utils/failures.dart';
import 'package:urban_smart_farming/features/crops/domain/entities/crop_profile.dart';
import 'package:urban_smart_farming/features/dashboard/presentation/bloc/dashboard_bloc.dart';
import 'package:urban_smart_farming/features/dashboard/presentation/bloc/dashboard_event.dart';
import 'package:urban_smart_farming/features/dashboard/presentation/bloc/dashboard_state.dart';
import 'package:urban_smart_farming/features/dashboard/presentation/widgets/metric_card.dart';
import 'package:urban_smart_farming/features/crops/presentation/widgets/virtual_pot.dart';

/// Pantalla principal del Dashboard para un cultivo específico
class DashboardScreen extends StatelessWidget {
  final String cropId;
  final PlantProfile? cropProfile;

  const DashboardScreen({required this.cropId, this.cropProfile, super.key});

  @override
  Widget build(BuildContext context) {
    return BlocProvider(
      create:
          (_) => getIt<DashboardBloc>(param1: cropId)..add(LoadDashboardData()),
      child: Scaffold(
        /*
        appBar: AppBar(
          title: const Text('Dashboard'),
          actions: [
            IconButton(
              icon: const Icon(Icons.settings),
              onPressed: () => context.push(AppRouter.settings),
            ),
          ],
        ),*/
        body: BlocBuilder<DashboardBloc, DashboardState>(
          builder: (context, state) {
            if (state is DashboardLoading) {
              return const Center(child: CircularProgressIndicator());
            }

            if (state is DashboardError) {
              return Center(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(Icons.error, size: 64, color: Colors.red),
                    const SizedBox(height: 16),
                    Text(state.message, textAlign: TextAlign.center),
                    const SizedBox(height: 16),
                    if (state.message == const NoDeviceFailure().message) ...[
                      ConnectVirtualPotButton(
                        cropId: cropId,
                        onConnected:
                            () => context.read<DashboardBloc>().add(
                              LoadDashboardData(),
                            ),
                      ),
                      const SizedBox(height: 8),
                    ],
                    ElevatedButton(
                      onPressed: () {
                        context.read<DashboardBloc>().add(LoadDashboardData());
                      },
                      child: const Text('Reintentar'),
                    ),
                  ],
                ),
              );
            }

            if (state is DashboardLoaded) {
              final sensorData = state.sensorData;

              return RefreshIndicator(
                onRefresh: () async {
                  context.read<DashboardBloc>().add(RefreshDashboardData());
                  await Future.delayed(const Duration(milliseconds: 500));
                },
                child: SingleChildScrollView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      // Última actualización
                      Center(
                        child: Text(
                          'Última actualización: ${_formatTime(sensorData.timestamp)}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                      const SizedBox(height: 20),

                      // Grid de métricas
                      GridView.count(
                        crossAxisCount: 2,
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        mainAxisSpacing: 16,
                        crossAxisSpacing: 16,
                        childAspectRatio: 0.85,
                        children: [
                          MetricCard(
                            title: 'Temperatura',
                            value: sensorData.temperature,
                            unit: '°C',
                            icon: Icons.thermostat,
                            status: sensorData.temperatureStatus,
                          ),
                          MetricCard(
                            title: 'Humedad',
                            value: sensorData.humidity,
                            unit: '%',
                            icon: Icons.water_drop,
                            status: sensorData.humidityStatus,
                          ),
                          MetricCard(
                            title: 'Luz',
                            value: sensorData.lightLevel,
                            unit: '%',
                            icon: Icons.wb_sunny,
                            status: sensorData.lightStatus,
                          ),
                        ],
                      ),

                      if (cropProfile != null) ...[
                        const SizedBox(height: 32),
                        _ProfileSection(profile: cropProfile!),
                      ],
                    ],
                  ),
                ),
              );
            }

            return const Center(child: Text('Iniciando...'));
          },
        ),
      ),
    );
  }

  String _formatTime(DateTime time) {
    return '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}:${time.second.toString().padLeft(2, '0')}';
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Sección de Perfil de Cultivo
// ─────────────────────────────────────────────────────────────────────────────
class _ProfileSection extends StatelessWidget {
  final PlantProfile profile;

  const _ProfileSection({required this.profile});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.eco, size: 20),
            const SizedBox(width: 8),
            Text(
              'Perfil: ${profile.name}',
              style: Theme.of(context)
                  .textTheme
                  .headlineSmall
                  ?.copyWith(fontWeight: FontWeight.bold),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          profile.description,
          style: Theme.of(context)
              .textTheme
              .bodySmall
              ?.copyWith(color: AppTheme.textSecondary),
        ),
        const SizedBox(height: 16),
        _ProfileParamRow(
          icon: Icons.thermostat,
          label: 'Temperatura óptima',
          value:
              '${profile.minTemperature.toStringAsFixed(0)} – ${profile.maxTemperature.toStringAsFixed(0)} °C',
        ),
        _ProfileParamRow(
          icon: Icons.water_drop,
          label: 'Humedad del suelo',
          value:
              '${profile.minSoilMoisture.toStringAsFixed(0)} – ${profile.maxSoilMoisture.toStringAsFixed(0)} %',
        ),
        _ProfileParamRow(
          icon: Icons.wb_sunny,
          label: 'Horas de luz diarias',
          value: '${profile.requiredLightHours} h',
        ),
      ],
    );
  }
}

class _ProfileParamRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;

  const _ProfileParamRow({
    required this.icon,
    required this.label,
    required this.value,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        children: [
          Icon(icon, size: 18, color: AppTheme.primaryGreen),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              label,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
          Text(
            value,
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
          ),
        ],
      ),
    );
  }
}
