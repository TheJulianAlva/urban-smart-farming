import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

/// Pide una foto: en móvil permite elegir cámara o galería.
Future<XFile?> pickPlantImage(BuildContext context) async {
  final hasCamera =
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android ||
          defaultTargetPlatform == TargetPlatform.iOS);

  var source = ImageSource.gallery;
  if (hasCamera) {
    final chosen = await showModalBottomSheet<ImageSource>(
      context: context,
      builder:
          (sheetContext) => SafeArea(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ListTile(
                  leading: const Icon(Icons.photo_camera),
                  title: const Text('Tomar foto'),
                  onTap:
                      () => Navigator.pop(sheetContext, ImageSource.camera),
                ),
                ListTile(
                  leading: const Icon(Icons.photo_library),
                  title: const Text('Elegir de la galería'),
                  onTap:
                      () => Navigator.pop(sheetContext, ImageSource.gallery),
                ),
              ],
            ),
          ),
    );
    if (chosen == null) return null;
    source = chosen;
  }

  return ImagePicker().pickImage(
    source: source,
    maxWidth: 1200,
    maxHeight: 1200,
    imageQuality: 85,
  );
}
