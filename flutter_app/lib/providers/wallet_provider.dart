import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../config/app_config.dart';
import '../models/models.dart';
import '../services/api_service.dart';
import 'auth_provider.dart';

class WalletProvider extends ChangeNotifier {
  final ApiService api;
  final AuthProvider auth;
  WalletProvider(this.api, this.auth);

  List<CoinPackage> packages = [];
  List<TxnItem> transactions = [];
  List<RechargeItem> recharges = [];
  String payToUpid = '';
  String? paymentQrUrl;
  String? payeeName;

  bool loading = false;
  bool submitting = false;
  String? error;

  Future<void> loadAll() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      await Future.wait([
        _loadPackages(),
        _loadTransactions(),
        _loadRecharges(),
        _loadPaymentQr(),
        auth.refreshUser(),
      ]);
    } catch (e) {
      error = e.toString();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> _loadPackages() async {
    final data = await api.get('${AppConfig.apiPrefix}/wallet/packages');
    packages = ((data['packages'] ?? []) as List)
        .map((e) => CoinPackage.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<void> _loadTransactions() async {
    final data = await api.get('${AppConfig.apiPrefix}/wallet/transactions',
        query: {'limit': '50'});
    transactions = ((data['transactions'] ?? []) as List)
        .map((e) => TxnItem.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<void> _loadRecharges() async {
    try {
      final data = await api.get('${AppConfig.apiPrefix}/wallet/my-recharges',
          query: {'limit': '20'});
      recharges = ((data['recharges'] ?? []) as List)
          .map((e) => RechargeItem.fromJson(Map<String, dynamic>.from(e)))
          .toList();
    } catch (_) {
      recharges = [];
    }
  }

  Future<void> _loadPaymentQr() async {
    try {
      final data = await api.get('${AppConfig.apiPrefix}/wallet/qr');
      paymentQrUrl = data['qr_url'] == null
          ? null
          : '${AppConfig.baseUrl}${data['qr_url']}';
      payToUpid = (data['upi_id'] ?? '').toString();
      payeeName = data['payee_name']?.toString();
    } catch (_) {
      payToUpid = '';
      paymentQrUrl = null;
      payeeName = null;
    }
  }

  /// Payment proof aur UTR server par validate hone ke baad deposit request banti hai.
  Future<RechargeItem> createRecharge({
    required CoinPackage pack,
    required String utr,
    required Uint8List screenshotBytes,
    required String screenshotName,
  }) async {
    submitting = true;
    notifyListeners();
    try {
      final data = await api.multipart(
        'POST',
        '${AppConfig.apiPrefix}/wallet/deposit',
        fields: {
          'amount': pack.price.toString(),
          'utr': utr,
          if (pack.id != 'custom') 'pack_id': pack.id,
        },
        files: [
          http.MultipartFile.fromBytes('screenshot', screenshotBytes,
              filename: screenshotName)
        ],
      );
      await _loadRecharges();
      return RechargeItem(
        id: (data['request_id'] ?? '').toString(),
        amountInr: pack.price,
        coins: (data['coins_to_receive'] as num?)?.toInt() ?? 0,
        status: 'pending',
      );
    } finally {
      submitting = false;
      notifyListeners();
    }
  }
}
