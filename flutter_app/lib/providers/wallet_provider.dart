import 'package:flutter/foundation.dart';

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

  /// Admin-uploaded payment QR (image + optional UPI id / payee name).
  PaymentQr? paymentQr;
  String? qrError;

  bool loading = false;
  bool submitting = false;
  String? error;

  Future<void> loadAll() async {
    loading = true;
    error = null;
    notifyListeners();
    // Har loader alag se guard — ek fail hone pe baaki phir bhi load hon
    // (warna sirf ek request fail hone par poora wallet blank ho jaata tha).
    await Future.wait([
      _guard(_loadPackages),
      _guard(_loadTransactions),
      _guard(_loadRecharges),
      _guard(_loadUpid),
      _guard(auth.refreshUser),
    ]);
    loading = false;
    notifyListeners();
  }

  Future<void> _guard(Future<void> Function() job) async {
    try {
      await job();
    } catch (e) {
      error ??= e.toString();
    }
  }

  Future<void> _loadPackages() async {
    final data = await api.get('${AppConfig.apiPrefix}/wallet/packages');
    // Backend `packages` list deta hai; defensive: map ho to values use karo
    final raw = data['packages'];
    final List<dynamic> list =
        raw is List ? raw : (raw is Map ? raw.values.toList() : const <dynamic>[]);
    packages = list
        .whereType<Map>()
        .map((e) => CoinPackage.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<void> _loadTransactions() async {
    final data = await api.get('${AppConfig.apiPrefix}/wallet/transactions', query: {'limit': '50'});
    transactions = ((data['transactions'] ?? []) as List).map((e) => TxnItem.fromJson(Map<String, dynamic>.from(e))).toList();
  }

  Future<void> _loadRecharges() async {
    try {
      final data = await api.get('${AppConfig.apiPrefix}/wallet/my-recharges', query: {'limit': '20'});
      recharges = ((data['recharges'] ?? []) as List).map((e) => RechargeItem.fromJson(Map<String, dynamic>.from(e))).toList();
    } catch (_) {
      recharges = [];
    }
  }

  Future<void> _loadUpid() async {
    try {
      final data = await api.get('${AppConfig.apiPrefix}/upid/get');
      payToUpid = (data['upid'] ?? '').toString();
    } catch (_) {
      payToUpid = '';
    }
  }

  /// Payment QR load karo (sheet open hone pe — provider me cache rehta hai).
  Future<void> loadPaymentQr() async {
    try {
      final data = await api.get('${AppConfig.apiPrefix}/wallet/qr');
      paymentQr = PaymentQr.fromJson(Map<String, dynamic>.from(data));
      qrError = null;
    } on ApiException catch (e) {
      paymentQr = null;
      qrError = e.status == 404 ? 'Admin ne abhi payment QR upload nahi kiya' : e.message;
    } catch (_) {
      paymentQr = null;
      qrError = 'QR load nahi ho paya — internet check karo';
    }
    notifyListeners();
  }

  /// QR deposit request bhejo (screenshot + UTR) — coins sirf admin approval
  /// ke baad credit hote hain. 400/409 errors ApiException me aate hain.
  Future<Map<String, dynamic>> submitDeposit({
    required num amount,
    String? packId,
    required String utr,
    required List<int> screenshotBytes,
    required String screenshotName,
  }) async {
    submitting = true;
    notifyListeners();
    try {
      final data = await api.multipart(
        'POST',
        '${AppConfig.apiPrefix}/wallet/deposit',
        fields: {
          'amount': amount.toString(),
          'utr': utr,
          if (packId != null && packId.isNotEmpty) 'pack_id': packId,
        },
        files: [ApiFile('screenshot', screenshotBytes, screenshotName)],
      );
      await _loadRecharges();
      await auth.refreshUser().catchError((_) {});
      return Map<String, dynamic>.from(data);
    } finally {
      submitting = false;
      notifyListeners();
    }
  }

  /// Recharge request create karo — coins tabhi milenge jab admin approve kare.
  Future<RechargeItem> createRecharge({required num amount, String? transactionRef}) async {
    submitting = true;
    notifyListeners();
    try {
      final data = await api.postJson('${AppConfig.apiPrefix}/wallet/recharge', {
        'amount': amount,
        'payment_method': 'upi',
        if (transactionRef != null && transactionRef.isNotEmpty) 'transaction_ref': transactionRef,
      });
      if (data['pay_to_upid'] != null) payToUpid = data['pay_to_upid'].toString();
      await _loadRecharges();
      return RechargeItem(
        id: (data['request_id'] ?? '').toString(),
        amountInr: amount,
        coins: (data['coins_to_receive'] as num?)?.toInt() ?? 0,
        status: 'pending',
      );
    } finally {
      submitting = false;
      notifyListeners();
    }
  }
}
