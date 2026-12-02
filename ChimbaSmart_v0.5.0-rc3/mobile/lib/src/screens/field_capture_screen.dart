import 'dart:io';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';
import '../services/local_store.dart';
import '../services/location_service.dart';

class FieldCaptureScreen extends StatefulWidget {
  final String initialType;
  const FieldCaptureScreen({super.key, this.initialType = 'sample'});

  @override
  State<FieldCaptureScreen> createState() => _FieldCaptureScreenState();
}

class _FieldCaptureScreenState extends State<FieldCaptureScreen> {
  final _form = GlobalKey<FormState>();
  final _project = TextEditingController();
  final _identifier = TextEditingController();
  final _description = TextEditingController();
  final _value = TextEditingController();
  final _unit = TextEditingController(text: 'g/t');
  final _dip = TextEditingController();
  String _collarKind = 'hole';
  final _from = TextEditingController();
  final _to = TextEditingController();
  final _depth = TextEditingController();
  final _lithology = TextEditingController();
  final _batch = TextEditingController();
  final _detectionLimit = TextEditingController();
  final _certifiedValue = TextEditingController();
  final _tolerance = TextEditingController(text: '10');
  final _duplicateOf = TextEditingController();
  String _type = 'sample';
  String _intervalKind = 'lithology';
  String _qaRole = 'primary';
  bool _belowDetection = false;

  @override
  void initState() {
    super.initState();
    _type = widget.initialType;
  }
  double? _lat;
  double? _lon;
  double? _accuracy;
  bool _saving = false;
  XFile? _photo;

  Future<void> _gps() async {
    try {
      final position = await LocationService.getCurrentPosition();
      if (!mounted) return;

      setState(() {
        _lat = position?.latitude;
        _lon = position?.longitude;
        _accuracy = position?.accuracy;
      });

      if (position == null) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('GPS haijapatikana. Ruhusu eneo na ujaribu tena.'),
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('GPS imeshindikana: $e')),
      );
    }
  }

  Future<void> _takePhoto() async {
    try {
      final image = await ImagePicker().pickImage(
        source: ImageSource.camera, imageQuality: 85, maxWidth: 2048, maxHeight: 2048,
      );
      if (image != null && mounted) setState(() => _photo = image);
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Picha haikupatikana: $error')),
      );
    }
  }

  Future<void> _storePhoto(String recordUuid) async {
    final photo = _photo;
    if (photo == null || _type != 'sample') return;
    final ext = path.extension(photo.path).toLowerCase();
    final mediaType = switch (ext) {
      '.jpg' || '.jpeg' => 'image/jpeg',
      '.png' => 'image/png',
      '.webp' => 'image/webp',
      _ => throw StateError('Picha lazima iwe JPEG, PNG au WEBP.'),
    };
    final dir = await getApplicationDocumentsDirectory();
    final targetDir = Directory(path.join(dir.path, 'attachments'));
    await targetDir.create(recursive: true);
    final target = path.join(targetDir.path, '$recordUuid$ext');
    await File(photo.path).copy(target);
    await LocalStore.instance.addAttachment(
      projectId: _project.text.trim(), sampleId: _identifier.text.trim().toUpperCase(),
      sampleRecordUuid: recordUuid, filePath: target,
      filename: path.basename(target), mediaType: mediaType,
    );
  }

  Map<String, dynamic> _payload() {
    final id = _identifier.text.trim();
    final description = _description.text.trim();

    final common = <String, dynamic>{
      'latitude': _lat,
      'longitude': _lon,
            'lat': _lat,
      'lon': _lon,
'gps_accuracy_m': _accuracy,
      'captured_at': DateTime.now().toUtc().toIso8601String(),
    };

    switch (_type) {
      case 'sample':
        return {
          ...common,
          'sample_id': id.toUpperCase(),
          'sample_type': 'rock_chip',
          'lithology': _lithology.text.trim().isEmpty
              ? null : _lithology.text.trim(),
          'description': description,
          'location_method': 'phone_gps',
        };
      case 'assay':
        return {
          ...common,
          'sample_id': id.toUpperCase(),
          'value_num': double.tryParse(_value.text.trim()),
          'unit': _unit.text.trim(),
          'qa_role': 'primary',
        };
      case 'collar':
        return {
          ...common,
          'hole_id': id.toUpperCase(),
          'kind': _collarKind,
          'depth_m': double.tryParse(_depth.text.trim()),
          'lat': _lat,
          'lon': _lon,
          'gps_accuracy_m': _accuracy,
        };
      case 'survey':
        return {
          'hole_id': id.toUpperCase(),
          'depth_m': double.tryParse(_depth.text.trim()),
          'azimuth_deg': double.tryParse(_value.text.trim()),
          'dip_deg': double.tryParse(_dip.text.trim()),
        };
      case 'interval':
        final intervalBase = {
          ...common,
          'hole_id': id.toUpperCase(),
          'from_m': double.tryParse(_from.text.trim()),
          'to_m': double.tryParse(_to.text.trim()),
        };
        if (_intervalKind == 'lithology') {
          return {
            ...intervalBase,
            'kind': 'lithology',
            'value_text': description,
            'unit': 'g/t',
          };
        }
        final payload = <String, dynamic>{
          ...intervalBase,
          'kind': 'assay',
          'value_num': double.tryParse(_value.text.trim()),
          'unit': _unit.text.trim(),
          'qa_role': _qaRole,
          'batch_id': _batch.text.trim().isEmpty ? null : _batch.text.trim().toUpperCase(),
          'tolerance_pct': double.tryParse(_tolerance.text.trim()) ?? 10,
        };
        final limit = double.tryParse(_detectionLimit.text.trim());
        if (_qaRole == 'primary') {
          payload['below_detection'] = _belowDetection;
          if (limit != null) payload['detection_limit'] = limit;
        } else if (_qaRole == 'blank') {
          payload['detection_limit'] = limit;
        } else if (_qaRole == 'standard') {
          payload['certified_value'] = double.tryParse(_certifiedValue.text.trim());
        } else {
          payload['duplicate_of_interval_uuid'] = _duplicateOf.text.trim();
        }
        return payload;
      case 'orientation':
        return {
          ...common,
          'lat': _lat,
          'lon': _lon,
          'strike_deg': double.tryParse(_value.text.trim()),
          'dip_deg': double.tryParse(_dip.text.trim()),
          'kind': 'compass',
        };
      case 'lithology':
        return {
          ...common,
          'identifier': id,
          'lithology': _lithology.text.trim(),
          'description': description,
          'record_subtype': 'surface_lithology',
        };
      case 'geophysics_observation':
      case 'gis_feature':
        return {
          ...common,
          'identifier': id,
          'description': description,
          'value': _value.text.trim(),
          'unit': _unit.text.trim(),
          'record_subtype': _type,
          'status': 'raw_field_observation',
        };
      default:
        throw StateError('Aina ya rekodi haitambuliki: $_type');
    }
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final needsGps = !['assay', 'interval', 'survey'].contains(_type);
    if (needsGps && (_lat == null || _lon == null)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Pima GPS kabla ya kuhifadhi.')),
      );
      return;
    }
    setState(() => _saving = true);
    try {
      final recordId = await LocalStore.instance.addRecord(
        kind: _type,
        projectId: _project.text.trim(),
        payload: _payload(),
        crs: 'EPSG:4326',
      );
      String? photoWarning;
      if (_photo != null && _type == 'sample') {
        try {
          await _storePhoto(recordId);
        } catch (error) {
          photoWarning = 'Rekodi imehifadhiwa lakini picha haikuhifadhiwa: $error';
        }
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(photoWarning ?? '$_type imehifadhiwa kwenye kifaa; inasubiri kusawazishwa: $recordId')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Imeshindikana kuhifadhi: $e')),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  void dispose() {
    _project.dispose();
    _identifier.dispose();
    _description.dispose();
    _value.dispose();
    _unit.dispose();
    _dip.dispose();
    _from.dispose();
    _to.dispose();
    _depth.dispose();
    _lithology.dispose();
    _batch.dispose();
    _detectionLimit.dispose();
    _certifiedValue.dispose();
    _tolerance.dispose();
    _duplicateOf.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Rekodi: ${_type.toUpperCase()}')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            TextFormField(
              controller: _project,
              decoration: const InputDecoration(labelText: 'UUID ya mradi'),
              validator: (v) => v == null || v.trim().isEmpty ? 'Mradi unahitajika' : null,
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _type,
              decoration: const InputDecoration(labelText: 'Aina ya rekodi'),
              items: const [
                DropdownMenuItem(value: 'sample', child: Text('Sampuli ya uso')),
                DropdownMenuItem(value: 'assay', child: Text('Matokeo ya assay')),
                DropdownMenuItem(value: 'collar', child: Text('Collar ya drillhole')),
                DropdownMenuItem(value: 'survey', child: Text('Survey station ya drillhole')),
                DropdownMenuItem(value: 'interval', child: Text('Interval ya drillhole')),
                DropdownMenuItem(value: 'orientation', child: Text('Muundo wa jiolojia')),
                DropdownMenuItem(value: 'lithology', child: Text('Maelezo ya miamba')),
                DropdownMenuItem(value: 'geophysics_observation', child: Text('Rekodi ya geophysics')),
                DropdownMenuItem(value: 'gis_feature', child: Text('Rekodi ya GIS')),
              ],
              onChanged: (v) => setState(() => _type = v ?? 'sample'),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _identifier,
              decoration: const InputDecoration(labelText: 'Kitambulisho'),
              validator: (v) => v == null || v.trim().isEmpty ? 'Kitambulisho kinahitajika' : null,
            ),
            if (_type == 'sample' || _type == 'lithology') ...[
              TextFormField(
                controller: _lithology,
                decoration: const InputDecoration(
                    labelText: 'Aina ya mwamba / Lithology'),
              ),
            ],
            if (_type == 'collar') ...[
              DropdownButtonFormField<String>(
                initialValue: _collarKind,
                decoration: const InputDecoration(labelText: 'Aina ya shimo'),
                items: const [
                  DropdownMenuItem(value: 'hole', child: Text('Drillhole')),
                  DropdownMenuItem(value: 'pit', child: Text('Pit')),
                  DropdownMenuItem(value: 'trench', child: Text('Trench')),
                ],
                onChanged: (value) => setState(() => _collarKind = value ?? 'hole'),
              ),
              TextFormField(
                controller: _depth,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                    labelText: 'Kina cha shimo (m)'),
                validator: (v) {
                  if (_type != 'collar') return null;
                  final n = double.tryParse(v ?? '');
                  return n == null || n <= 0 ? 'Weka kina sahihi' : null;
                },
              ),
            ],
            if (_type == 'geophysics_observation' || _type == 'gis_feature') ...[
              TextFormField(
                controller: _value,
                decoration: const InputDecoration(
                    labelText: 'Thamani / jina la layer (hiari)'),
              ),
              TextFormField(
                controller: _unit,
                decoration: const InputDecoration(
                    labelText: 'Kipimo au aina ya data'),
              ),
            ],
            if (_type == 'assay') ...[
              TextFormField(
                controller: _value,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Kiwango cha assay'),
              ),
              TextFormField(controller: _unit, decoration: const InputDecoration(labelText: 'Kipimo')),
            ],
            if (_type == 'survey') ...[
              TextFormField(
                controller: _depth,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Kina cha survey (m)'),
                validator: (v) => double.tryParse(v ?? '') == null || double.parse(v!) < 0
                    ? 'Weka kina sahihi' : null,
              ),
              TextFormField(
                controller: _value,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Azimuth (0–360°)'),
                validator: (v) {
                  final n = double.tryParse(v ?? '');
                  return n == null || n < 0 || n > 360 ? 'Azimuth iwe 0–360°' : null;
                },
              ),
              TextFormField(
                controller: _dip,
                keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
                decoration: const InputDecoration(labelText: 'Dip (-90 hadi +90°)'),
                validator: (v) {
                  final n = double.tryParse(v ?? '');
                  return n == null || n < -90 || n > 90 ? 'Dip iwe -90 hadi +90°' : null;
                },
              ),
            ],
            if (_type == 'interval') ...[
              DropdownButtonFormField<String>(
                initialValue: _intervalKind,
                decoration: const InputDecoration(labelText: 'Aina ya interval'),
                items: const [
                  DropdownMenuItem(value: 'lithology', child: Text('Lithology')),
                  DropdownMenuItem(value: 'assay', child: Text('Downhole assay')),
                ],
                onChanged: (value) => setState(() => _intervalKind = value ?? 'lithology'),
              ),
              TextFormField(
                controller: _from,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Kuanza (m)'),
                validator: (v) => double.tryParse(v ?? '') == null
                    ? 'Weka kina cha kuanzia' : null,
              ),
              TextFormField(
                controller: _to,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Mwisho (m)'),
                validator: (v) {
                  final from = double.tryParse(_from.text);
                  final to = double.tryParse(v ?? '');
                  return from == null || to == null || to <= from
                      ? 'Kina cha mwisho lazima kizidi cha mwanzo' : null;
                },
              ),
              if (_intervalKind == 'lithology')
                TextFormField(
                  controller: _description,
                  decoration: const InputDecoration(labelText: 'Lithology / domain'),
                  validator: (v) => _intervalKind == 'lithology' && (v == null || v.trim().isEmpty)
                      ? 'Weka lithology/domain' : null,
                ),
              if (_intervalKind == 'assay') ...[
                TextFormField(
                  controller: _value,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(labelText: 'Raw assay value'),
                  validator: (v) {
                    if (_intervalKind != 'assay') return null;
                    final value = double.tryParse(v ?? '');
                    return value == null || value < 0 ? 'Weka raw assay isiyo hasi' : null;
                  },
                ),
                TextFormField(
                  controller: _unit,
                  decoration: const InputDecoration(labelText: 'Unit (no automatic conversion)'),
                  validator: (v) => _intervalKind == 'assay' && (v == null || v.trim().isEmpty)
                      ? 'Unit inahitajika' : null,
                ),
                DropdownButtonFormField<String>(
                  initialValue: _qaRole,
                  decoration: const InputDecoration(labelText: 'Laboratory QA/QC role'),
                  items: const [
                    DropdownMenuItem(value: 'primary', child: Text('Primary assay')),
                    DropdownMenuItem(value: 'blank', child: Text('Blank')),
                    DropdownMenuItem(value: 'standard', child: Text('Certified standard')),
                    DropdownMenuItem(value: 'duplicate', child: Text('Duplicate')),
                  ],
                  onChanged: (value) => setState(() => _qaRole = value ?? 'primary'),
                ),
                TextFormField(
                  controller: _batch,
                  decoration: const InputDecoration(labelText: 'Laboratory batch ID'),
                ),
                if (_qaRole == 'primary' || _qaRole == 'blank')
                  TextFormField(
                    controller: _detectionLimit,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Detection limit'),
                    validator: (v) {
                      if (_qaRole == 'blank' || (_qaRole == 'primary' && _belowDetection)) {
                        final value = double.tryParse(v ?? '');
                        return value == null || value < 0 ? 'Detection limit inahitajika' : null;
                      }
                      return null;
                    },
                  ),
                if (_qaRole == 'primary')
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Result is below detection limit'),
                    value: _belowDetection,
                    onChanged: (value) => setState(() => _belowDetection = value ?? false),
                  ),
                if (_qaRole == 'standard') ...[
                  TextFormField(
                    controller: _certifiedValue,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Certified value'),
                    validator: (v) {
                      if (_qaRole != 'standard') return null;
                      final value = double.tryParse(v ?? '');
                      return value == null || value <= 0 ? 'Weka certified value chanya' : null;
                    },
                  ),
                  TextFormField(
                    controller: _tolerance,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Control tolerance (%)'),
                    validator: (v) {
                      final value = double.tryParse(v ?? '');
                      return value == null || value <= 0 || value > 100
                          ? 'Tolerance iwe zaidi ya 0 hadi 100%' : null;
                    },
                  ),
                ],
                if (_qaRole == 'duplicate')
                  TextFormField(
                    controller: _duplicateOf,
                    decoration: const InputDecoration(labelText: 'Primary interval UUID'),
                    validator: (v) => _qaRole == 'duplicate' && (v == null || v.trim().length != 36)
                        ? 'Weka UUID ya primary assay interval' : null,
                  ),
              ],
            ],
            if (_type == 'orientation') ...[
              TextFormField(
                controller: _value,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Strike RHR (°)'),
              ),
              TextFormField(
                controller: _dip,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Dip (°)'),
              ),
            ],
            TextFormField(
              controller: _description,
              maxLines: 3,
              decoration: const InputDecoration(labelText: 'Maelezo'),
            ),
            const SizedBox(height: 12),
            if (_type == 'sample') ...[
              OutlinedButton.icon(
                onPressed: _saving ? null : _takePhoto,
                icon: const Icon(Icons.camera_alt),
                label: Text(_photo == null ? 'Piga picha ya sampuli' : 'Picha imechaguliwa: ${path.basename(_photo!.path)}'),
              ),
            ],
            OutlinedButton.icon(
              onPressed: _gps,
              icon: const Icon(Icons.my_location),
              label: Text(_lat == null
                  ? 'Pima GPS'
                  : 'GPS ${_lat!.toStringAsFixed(6)}, ${_lon!.toStringAsFixed(6)}'),
            ),
            if (_accuracy != null)
              Text('Usahihi: ${_accuracy!.toStringAsFixed(1)} m',
                  style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _saving ? null : _save,
              child: Text(_saving ? 'Inahifadhi...' : 'Hifadhi bila mtandao'),
            ),
          ],
        ),
      ),
    );
  }
}
