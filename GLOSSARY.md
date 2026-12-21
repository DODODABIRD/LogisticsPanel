# Panel Logistik

An internal panel for the staff of a business that runs its own stock: it buys goods from suppliers (Pemasok), stores them on shelves in its Gudang, and sells them through its own marketplace shops. Canonical terms are the ones used in the ERD and the UI.

## Language

### Places

**Gudang**:
A warehouse run by the business.
_Avoid_: Warehouse (except as the ERD column name), depot, hub

**Rak Area**:
One shelf in one **Gudang**, identified by the Gudang plus the shelf name. The same shelf name may exist in two Gudang.
_Avoid_: Bin, slot, location

**Rak SKU**:
The fact that an **Inventory List** SKU can be found on a **Rak Area**. A SKU has one main shelf on its Inventory List row and may have more Rak SKU rows.
_Avoid_: Placement, slotting

**Denah Gudang**:
The map of one **Gudang**: its **Rak Area** drawn as rack faces and coloured by stock status, **On Hand** or units sold. The position is read from the shelf name, zone-aisle-rack-level-slot (24D-1-E1-3-2); a name in another format is still shown, apart.
_Avoid_: Floor plan, layout

**Rute Ambil**:
The order in which a picker visits the shelves for the **Pesanan** that are Diproses: aisle by aisle, every second aisle walked backwards, starting and ending at the packing table.
_Avoid_: Pick path, picking list

### Goods and stock

**Inventory List**:
The stock of one SKU: what it is, where it lies and how many there are. A SKU lives in exactly one **Gudang**.
_Avoid_: Inventaris, Produk (the old model's words), item

**On Hand**:
How many units are physically in the **Gudang**.
_Avoid_: Stok fisik

**Order Allocated**:
The part of **On Hand** promised to **Pesanan** that are Diproses or Menunggu Pickup.
_Avoid_: Stok booked, held

**Promo Reserved**:
The part of **On Hand** staff set aside for a promotion. Orders can't use it.

**Available**:
**On Hand** minus **Order Allocated** minus **Promo Reserved**: what can still be promised to new **Pesanan**. Calculated by the database.
_Avoid_: Stok siap jual, free stock

**On The Way**:
Units in **Pembelian** that the **Pemasok** has shipped and that haven't arrived yet.

**Kategori Sekunder / Kategori Tersier**:
The category tree. Primary is a label on a Kategori Sekunder; each SKU has one Kategori Tersier.

### Buying

**Pemasok**:
A supplier the business buys from, often through 1688.
_Avoid_: Seller, vendor

**Pembelian**:
One purchase from a **Pemasok** for one **Gudang**.
_Avoid_: Inbound (except in table names), PO, restock

**Produk Pembelian**:
A product as it is bought. It belongs to the **Inventory List** row with the same SKU code; nothing else links them.
_Avoid_: Inbound item

**Detail Pembelian**:
One **Produk Pembelian** line of a **Pembelian**: units bought, units that arrived (Jumlah Penerimaan) and units accepted into stock (Jumlah Diterima). The difference between the last two is damaged goods.

**Saran Pembelian**:
How many units of a SKU to buy now, calculated from its sales and its **Posisi Stok**. Advice only; it creates no **Pembelian**.
_Avoid_: Restock suggestion, auto order

**Posisi Stok**:
**Available** plus **On The Way** plus units in **Pembelian** that are still Dipesan, minus units in **Pesanan** that are still Baru.

### Selling

**Toko Marketplace**:
One of the business's own shops on a marketplace such as Shopee or Tokopedia.
_Avoid_: Store, channel, Toko Integrasi

**Produk Marketplace**:
A product listing on a marketplace, identified by its Product ID.
_Avoid_: Listing

**Pesanan**:
One order from a **Toko Marketplace**.
_Avoid_: Outbound (except in table names), transaction, sale

**Detail Pesanan**:
One SKU line of a **Pesanan**: which **Inventory List** SKU leaves the Gudang and which **Produk Marketplace** was sold.

**Pembeli**:
The person who placed a **Pesanan**.
_Avoid_: Penerima, customer

### Stock history

**Riwayat Stok Marketplace**:
One event that changed stock, with its package number and the account that did it. A sale names its **Toko Marketplace**; a **Pembelian** has none.

**Riwayat Stok Detail**:
One SKU line of that event: stock before, change, stock after.

**Riwayat Stok SKU**:
A SKU as the stock history knows it, with its shelf and title at the last change.

**Kartu Stok**:
The stock history of one SKU in order, with every **Selisih**.

**Selisih**:
Units that changed between two history entries, or since the last one, without an entry of their own.
_Avoid_: Error, loss (the cause isn't known)
