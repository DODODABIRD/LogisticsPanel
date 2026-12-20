# Spec: Proses Pesanan

Status: ready-for-human (the code is done; the fees need confirming and the go-live steps need running)

Staff take a **Pesanan** from Baru to Selesai with buttons, and stock, **Pengiriman** and **Mutasi Tagihan** are updated along the way. The ERD may still change, so these rules don't depend on table names. Check any new ERD against them.

## Rules

| Action | Status | Effect |
|---|---|---|
| Proses | Baru → Diproses | Adds to **Stok Booked**. Refused if **Stok Siap Jual** is too low or the order has no goods. |
| Kemas | Diproses → Dikemas | Records courier, service and ongkir, and charges fulfillment, packing and ongkir. |
| Kirim | Dikemas → Dikirim | Records the resi and handover time. Takes the goods out of **Stok Fisik** and **Stok Booked**. |
| Selesaikan | Dikirim → Selesai | The **Pengiriman** becomes Terkirim. |
| Batalkan | Baru or Diproses → Dibatalkan | Releases any booked stock. |

- A bundle uses the stock of its **Komponen Bundle**.
- Only Diproses and Dikemas orders hold **Stok Booked**. Baru orders don't.
- Each action happens completely or not at all, and can't run twice on the same order.
- In the panel, an order's status only changes through these actions. Its details can be edited only while it is Baru, and it can be deleted only while Baru or Dibatalkan. The superuser can still bypass this in Django admin.

## What a new ERD must still be able to store

- The order's status, its **Gudang**, and its goods with quantities.
- Physical and booked stock per **Produk** per **Gudang**.
- Which **Produk** make up a bundle, and how many of each.
- One courier, service, unique resi, ongkir and handover time per order.
- Fees linked to an order.

## To confirm

- [ ] Fees: fulfillment Rp 3.500; packing Rp 2.000 (Standar) or Rp 5.000 (other). Taken from the seed data.
- [ ] A packed order can't be cancelled, because its fees are already charged.

## Going live

The live database was seeded under the old rule, where Baru orders were booked too, and it must not be re-seeded. With the laptop's `.env` pointing at Supabase:

1. Run `python manage.py hitung_ulang_booked` and review the differences.
2. Run it again with `--simpan` just before pushing the code.

## Out of scope

Bulk processing, label printing, marketplace API sync, returns, receiving an **Inbound**, stock history.
