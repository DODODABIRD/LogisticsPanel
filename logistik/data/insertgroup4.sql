-- The team's data with personal details masked, because this repo is public: suppliers, contacts, phone
-- numbers, buyers, staff accounts, and order, package and tracking numbers.
-- The real file is insertgroup4.asli.sql. It is gitignored: never commit it.

INSERT INTO Gudang (NamaGudang, Alamat) 
VALUES
('UENAKE','-'),
('SukaJaya','-'),
('SukaJadi','-'),
('Lavera', '-'),
('gbcstoree','-');

INSERT INTO RakArea (Gudang, NamaRak, AreaGudang, JenisRak, Catatan) VALUES
('UENAKE','24D-1-E1-3-2', 'Default Picking Area', 'Rak Pengambilan Barang', '-'),
('UENAKE','24D-1-E2-5-1', 'Default Picking Area', 'Rak Pengambilan Barang','DK2FG L; DK2FG M'),
('UENAKE', '24D-1-E3-4-2', 'Default Picking Area', 'Rak Pengambilan Barang','Gunting rambut 1 set OMHR9LBK; Set Alat Gunting Rambut Salon 7RHXOSBL; Peralatan Set Gunting Rambut OMHZBHSV'),
('UENAKE','24D-1-E1-3-1', 'Default Picking Area', 'Rak Pengambilan Barang', '-'),
('UENAKE', '24D-1-E1-6-1', 'Default Picking Area', 'Rak Pengambilan Barang', '-'),
('UENAKE','24D-1-E1-4-2', 'Default Picking Area', 'Rak Pengambilan Barang', '-'),
('UENAKE', '24D-1-E1-1-2', 'Default Picking Area', 'Rak Pengambilan Barang','-');

INSERT INTO KategoriSekunder (SecondaryCategory, PrimaryCategory) VALUES
('Perawatan','Uenake'),
('Kesehatan', 'Uenake'),
('Perkakas', 'Uenake'),
('Rumah Tangga', 'Uenake'),
('Olahraga','Uenake');

INSERT INTO KategoriTersier (TertiaryCategory, SecondaryCategory) VALUES
('Korek Kuping', 'Perawatan'),
('Korektor Kaki', 'Kesehatan'),
('Masker', 'Kesehatan'),
('Sisir', 'Perawatan'),
('Penyangga Kaki', 'Kesehatan'),
('Alat Jam', 'Perkakas'),
('Senter', 'Rumah Tangga'),
('Matras Yoga', 'Olahraga');

INSERT INTO InventoryList (SKUName, ImageURL, Title, WeightG,LengthCm, WidthCm,HeightCm, Warehouse, Shelf, OnHand, OrderAllocated, PromoReserved, OnTheWay, StockAlert, ForecastedDailySales, EstAvailableDays, SalesStatus, TertiaryCategory, SKUType, Note) VALUES
('8RHR1TSV','https://res.bigseller.pro/sku/images/merchantsku/636608/44646539_1717657052944.jpg?imageView2/1/w/300/h/300', 'Pembersih telinga 1 set isi 8 pcs', 0.00, 0.00, 0.00, 0.00, 'UENAKE', '24D-1-E1-3-2', 10, 0, 0, 0, 7, 0.14, 71, 'Active', 'Korek Kuping', 'Single SKU', NULL),
('5RHR1TSV','https://res.bigseller.pro/sku/images/merchantsku/636608/34325579_1698813075702.jpg?imageView2/1/w/300/h/300', 'Pembersih Telinga Korek Kuping Ear Wax Picker 5-7 PCS', 60.00, 5.00, 10.00, 2.00, 'UENAKE', '24D-1-E1-3-2', 15, 0, 0, 0, 5, 0.29, 51, 'Active', 'Korek Kuping', 'Single SKU', NULL),
('HalluxKain','https://res.bigseller.pro/sku/images/merchantsku/636608/922825_1756132678105.jpg?imageView2/1/w/300/h/300', 'Hallux kain 1 pasang', 0.00, 0.00, 0.00, 0.00, 'UENAKE', '24D-1-E2-5-1', 6, 0, 0, 0, 0, 0.00, NULL, 'Active', 'Korektor Kaki', 'Single SKU', NULL),
('maskDuckbillHitam','https://res.bigseller.pro/sku/images/merchantsku/636608/213004_1756731903969.jpg?imageView2/1/w/300/h/300', 'Masker Duckbill Hitam', 0.00, 0.00, 0.00, 0.00, 'UENAKE', '24D-1-E3-4-2', 810, 1, 0, 0, 50, 1.14, 711, 'Active', 'Masker', 'Single SKU', NULL),
('maskDuckbill', 'https://res.bigseller.pro/sku/images/merchantsku/636608/34325648_1698813075349.jpg?imageView2/1/w/300/h/300', 'Masker Duckbill 3 ply Earloop Putih', 10.00, 10.00, 10.00, 1.00, 'UENAKE', '24D-1-E3-4-2', 729, 2, 0, 0, 0, 7.43, 98, 'Active', 'Masker', 'Single SKU', NULL),
('7RHX24MC','https://res.bigseller.pro/sku/images/merchantsku/636608/34325710_1698816643149.jpg?imageView2/1/w/300/h/300', 'Sisir Balisong - Multi Color', 150.00, 22.00, 3.00, 1.00, 'UENAKE', '24D-1-E1-3-1', 9, 0, 0, 0, 5, 0.14, 64, 'Active', 'Sisir', 'Single SKU', NULL),
('AFOmalam','https://res.bigseller.pro/sku/images/merchantsku/636608/35508223_1701567638765.jpg?imageView2/1/w/300/h/300', 'Ankle Foot Orthosis AFO Sleeping Foot Drop Night Brace Penyangga Cidera Tumit Otot Stroke Ortosis Kaki Penurunan Kaki Hemiplegia Belat Malam Hari', 200.00, 30.00, 30.00, 1.00, 'UENAKE', '24D-1-E1-6-1', 233, 0, 0, 0, 15, 0.71, 328, 'Active', 'Penyangga Kaki', 'Single SKU', NULL),
('7ROT07BK','https://res.bigseller.pro/sku/images/merchantsku/636608/34325545_1698813075896.jpg?imageView2/1/w/300/h/300', 'Alat Reparasi Service Servis Jam Tangan Watch Repair Tool Kit Set 147 in 1', 650.00, 20.00, 30.00, 5.00, 'UENAKE', '24D-1-E3-4-2', 3, 0, 0, 0, 2, 0.57, 10, 'Active', 'Alat Jam', 'Single SKU', NULL),
('OMFL2MSV','https://res.bigseller.pro/sku/images/merchantsku/636608/34325650_1698813075498.jpg?imageView2/1/w/300/h/300', 'Lampu Senter LED Mini Stainless steel Baterai A3 (AAA)', 40.00, 2.00, 10.00, 1.00, 'UENAKE', '24D-1-E1-3-2', 2, 0, 0, 0, 0, 0.00, NULL, 'Active', 'Senter', 'Single SKU', NULL),
('OMWS2OBL','https://res.bigseller.pro/sku/images/merchantsku/636608/363073_1795164734317.jpg?imageView2/1/w/300/h/300', 'Alat press jam', 0.00, 0.00, 0.00, 0.00, 'UENAKE', '24D-1-E1-4-2', 0, 0, 0, 0, 0, 0.14, 0, 'Active', 'Alat Jam', 'Single SKU', NULL),
('OMSEBNMC','https://res.bigseller.pro/sku/images/merchantsku/636608/34325734_1698813075056.jpg?imageView2/1/w/300/h/300', 'MATRAS YOGA KARPET PILATES ALAS SENAM MAT tebal 3 mm', 2000.00, 15.00, 61.00, 15.00, 'UENAKE', '24D-1-E1-1-2', 2, 0, 0, 0, 0, 0.00, NULL, 'Active', 'Matras Yoga', 'Single SKU', NULL);

INSERT INTO TokoMarketplace (IDToko, NamaToko, Marketplace) VALUES
('TK01', 'UENAKE','TikTok'),
('TK02', 'Uenake', 'Shopee'),
('TK03', 'UENAKEshop', 'Lazada'),
('TK04', 'Sadika_Olshop', 'Shopee'),
('TK05', 'Barbosa Medium WP','Tokopedia');

INSERT INTO Pemasok (Pemasok, Kontak, NomorTelepon) VALUES
('Pemasok 1', 'Kontak 1', '080000000001'),
('Pemasok 2', 'Kontak 2', '080000000002'),
('Pemasok 3', 'Kontak 3', '080000000003'),
('Pemasok 4', 'Kontak 4', '080000000004'),
('Pemasok 5', 'Kontak 5', '080000000005');

INSERT INTO InboundPembelian (NomorPembelian, NomorPesanan1688, GudangTujuan, JumlahBarang, OngkosKirim, BiayaLainnya, MetodePembayaran, HargaTotal, Pemasok, Pembuat, PetugasPembelian, MetodePengiriman, NomorResi, PerkiraanWaktuTiba, WaktuKonfirmasi, WaktuDikirim, WaktuDiterima, WaktuDibuat, WaktuPemesananMarketplace, Catatan, StatusPembelian) VALUES
('POKDN0027968', '1688-0001', 'UENAKE', 10, 0, 0,'COD', 79060, 'Pemasok 1', 'staf1@contoh.id', 'staf1@contoh.id', 'JNE Reguler', 'RESI-0001', '2026-12-15 18:00:00', '2026-12-15 17:37:00', '2026-12-15 17:37:00', '2026-12-15 17:38:00', '2026-12-14 08:38:00', '2026-12-14 08:30:00', 'Barang 1 set rusak, perlu diretur', 'Selesai'),
('POKDN0027969', '1688-0002', 'UENAKE',10,0, 0,'COD',35840, 'Pemasok 2', 'staf1@contoh.id', 'staf1@contoh.id', 'SiCepat Reguler', 'RESI-0002', '2026-12-16 16:00:00', '2026-12-16 14:59:00', '2026-12-16 14:59:00', '2026-12-16 15:00:00', '2026-12-14 08:40:00', '2026-12-14 08:35:00', 'Lengkap sesuai pesanan', 'Selesai'),
('POKDN0027978', '1688-0003', 'UENAKE', 5, 0, 0 , 'COD',153810, 'Pemasok 3', 'staf1@contoh.id', 'staf1@contoh.id', 'J&T Express', 'RESI-0003', '2026-12-16 12:00:00', '2026-12-16 09:35:00', '2026-12-16 09:35:00', '2026-12-16 09:36:00', '2026-12-14 16:21:00', '2026-12-14 16:15:00', 'Barang aman semua', 'Selesai'),
('POKDN0027992', '1688-0004', 'UENAKE', 3, 0, 0, 'BCA', 600, 'Pemasok 4', 'staf1@contoh.id', 'staf1@contoh.id', 'J&T Express', 'RESI-0004', '2026-12-16 22:00:00', '2026-12-16 21:02:00', '2026-12-16 21:02:00', '2026-12-16 21:19:00', '2026-12-16 21:01:00', '2026-12-16 20:55:00', 'Barang cepat sampai, aman semua', 'Selesai'),
('POKDN0027965', '1688-0005', 'UENAKE', 5, 0, 0, 'Dana',110000, 'Pemasok 5', 'staf1@contoh.id', 'staf1@contoh.id', 'JNE Reguler', 'RESI-0005', '2026-12-14 17:00:00', '2026-12-14 14:15:00', '2026-12-14 14:15:00', '2026-12-14 14:20:00', '2026-12-13 10:15:00', '2026-12-13 10:05:00', 'Lengkap', 'Selesai');

INSERT INTO InboundDetailPembelian (NomorPembelian, NomorSKU, JumlahPembelian, BiayaDibagiTunggal, JumlahDiterima, JumlahPenerimaanPembelian) VALUES
('POKDN0027968', '8RHR1TSV', 10, 0, 8, 63248),
('POKDN0027969', '5RHR1TSV', 10, 0,10, 35840),
('POKDN0027978', 'HalluxKain', 5, 0, 5,153810),
('POKDN0027992', 'maskDuckbillHitam', 1, 0, 1, 200),
('POKDN0027992', 'maskDuckbill', 2, 0, 3, 600),
('POKDN0027965', '7RHX24MC', 5, 0, 5,110000);

INSERT INTO ProdukMarketplace (ProductID,NamaProduk, Kategori) VALUES
('1729619248050178376', 'Sisir Besi Lipat Butterfly Comb','Perawatan & Kecantikan'),
('6184518035','Masker Duckbill 3 ply Earloop Putih','Kesehatan'),
('23685590797','Plantar Fasciitis Night Splint Ankle Foot Orthosis AFO Sleeping Foot Drop Night Brace Penyangga Cidera Tumit Otot Stroke Ortosis Kaki Penurunan Kaki Hemiplegia Belat Malam Hari', 'Kesehatan'),
('20371605267', 'Alat Reparasi Service Servis Jam Tangan Watch Repair Tool Kit Set 147 in 1','Jam Tangan'),
('1729864052509018440','Ankle Foot Orthosis AFO Sleeping Foot Drop Night Brace Penyangga Cidera Tumit Otot Stroke Ortosis Kaki Penurunan Kaki Hemiplegia Belat Malam Hari','Kesehatan'),
('1732516961107150152','Masker Duckbill 3 ply Earloop Hitam', 'Olahraga & Outdoor'),
('43705099518','Alat Press Jam Tangan Reparasi Jam Tangan Press Tool Kit', 'Jam Tangan');

INSERT INTO OutboundPesanan (NomorPesanan, StatusPesanan, IDToko, WaktuPesanan, NamaPembeli, Voucher, TotalPesanan, MetodePembayaran) VALUES
('ORDER-0001', 'Menunggu Pickup', 'TK01', '2026-12-18 16:24:00', 'Pembeli 1', 0.00, 52437, 'Prepaid'),
('ORDER-0002', 'Menunggu Pickup', 'TK02', '2026-12-18 15:20:00','Pembeli 2', 46545.00, 111455, 'Prepaid'),
('ORDER-0003', 'Menunggu Pickup', 'TK02', '2026-12-18 13:29:00','Pembeli 3', 18538.00, 81962, 'COD'),
('ORDER-0004', 'Sudah Dikirim', 'TK01', '2026-12-17 13:59:00', 'Pembeli 4', 0.00, 146000, 'Prepaid'),
('ORDER-0005','Sudah Dikirim', 'TK02', '2026-12-16 12:38:00','Pembeli 5', 17600.00, 77400, 'COD');

INSERT INTO OutboundDetailPesanan (NomorPesanan, SKUGudang, Jumlah,HargaSatuan, ProductID) VALUES
('ORDER-0001', '7RHX24MC', 1,45000.00, '1729619248050178376'),
('ORDER-0002', 'maskDuckbill', 1, 0.00, '6184518035'),
('ORDER-0002', 'AFOmalam', 1, 145000.00,'23685590797'),
('ORDER-0003','maskDuckbill', 1, 0.00, '6184518035'),
('ORDER-0003', '7ROT07BK', 1, 95000.00,'20371605267'),
('ORDER-0004','AFOmalam', 1, 145000.00, '1729864052509018440'),
('ORDER-0004','maskDuckbillHitam', 1, 0.00, '1732516961107150152'),
('ORDER-0005', 'OMWS2OBL', 1, 88000.00, '43705099518');

INSERT INTO RiwayatStokMarketplace (NoDaftar, NoPaket,IDToko) VALUES
('ORDER-0001', 'PAKET-0001','TK01'),
('ORDER-0002', 'PAKET-0002', 'TK02'),
('ORDER-0003', 'PAKET-0003','TK02'),
('ORDER-0004', 'PAKET-0004', 'TK01'),
('POKDN0027992', NULL, NULL),
('ORDER-0005', 'PAKET-0005', 'TK02'),
('POKDN0027969', NULL, NULL),
('POKDN0027978', NULL, NULL),
('POKDN0027968', NULL, NULL);

INSERT INTO PeristiwaStok (NoDaftar, Jenis, Akun) VALUES
('ORDER-0001', 'Penjualan', 'staf2@contoh.id'),
('ORDER-0002', 'Penjualan', 'staf2@contoh.id'),
('ORDER-0003', 'Penjualan', 'staf2@contoh.id'),
('ORDER-0004', 'Penjualan', 'staf2@contoh.id'),
('POKDN0027992', 'Pembelian', 'staf1@contoh.id'),
('ORDER-0005', 'Penjualan', 'staf2@contoh.id'),
('POKDN0027969', 'Pembelian', 'staf3@contoh.id'),
('POKDN0027978', 'Pembelian', 'staf2@contoh.id'),
('POKDN0027968', 'Pembelian', 'staf3@contoh.id');

INSERT INTO RiwayatStokDetail (NoDaftar, Jenis, NomorSKU, StokAwal, Perubahan, Waktu) VALUES
('ORDER-0001', 'Penjualan','7RHX24MC', 9,-1, '2026-12-18 16:59:00'),
('ORDER-0002', 'Penjualan', 'AFOmalam', 233, -1, '2026-12-18 15:36:00'),
('ORDER-0002', 'Penjualan','maskDuckbill', 729, -1,'2026-12-18 15:36:00'),
('ORDER-0003', 'Penjualan', 'maskDuckbill', 730, -1,'2026-12-18 13:55:00'),
('ORDER-0003', 'Penjualan', '7ROT07BK', 4,-1, '2026-12-18 13:55:00'),
('ORDER-0004', 'Penjualan','maskDuckbillHitam', 812, -1,'2026-12-17 14:45:00'),
('ORDER-0004', 'Penjualan','AFOmalam',234, -1,'2026-12-17 14:45:00'),
('POKDN0027992', 'Pembelian', 'maskDuckbillHitam', 811, 1,'2026-12-16 21:19:00'),
('POKDN0027992', 'Pembelian', 'maskDuckbill', 740,3, '2026-12-16 21:17:00'),
('ORDER-0005', 'Penjualan', 'OMWS2OBL', 1, -1, '2026-12-16 15:16:00'),
('POKDN0027969', 'Pembelian', '5RHR1TSV', 5, 10, '2026-12-16 15:00:00'),
('POKDN0027978', 'Pembelian','HalluxKain',1,5, '2026-12-16 09:36:00'),
('POKDN0027968', 'Pembelian', '8RHR1TSV', 2, 8,'2026-12-15 17:38:00');