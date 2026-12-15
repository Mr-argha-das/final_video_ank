import 'package:flutter/foundation.dart';

import '../config/app_config.dart';
import '../services/api_service.dart';

/// Admin panel me set kiya gaya WhatsApp support number.
///
/// App ka floating WhatsApp button isi number pe chat kholta hai.
/// Number backend se aata hai (`GET /whatsapp/get`) — admin panel se change
/// hone pe agli launch pe naya number milta hai.
class WhatsAppProvider extends ChangeNotifier {
  final ApiService api;
  WhatsAppProvider(this.api);

  String number = '';
  String url = '';
  bool loading = false;
  bool loaded = false;

  bool get hasNumber => number.isNotEmpty;

  Future<void> load({bool force = false}) async {
    if (loading || (loaded && !force)) return;
    loading = true;
    notifyListeners();
    try {
      final data = await api.get('${AppConfig.apiPrefix}/whatsapp/get');
      number = (data['number'] ?? '').toString();
      url = (data['whatsapp_url'] ?? '').toString();
      if (url.isEmpty && number.isNotEmpty) url = 'https://wa.me/$number';
      loaded = true;
    } catch (_) {
      // Network/server issue — defaults (empty) rahen, FAB snackbar dikhayega
    } finally {
      loading = false;
      notifyListeners();
    }
  }
}
