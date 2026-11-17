# WEBIX UI BEST PRACTICES & ANTI-BUG GUIDELINES (WEBIX.MD)
**Standar Resmi Pengembangan Frontend Webix UI untuk Sistem POS Enterprise**

Dokumen ini disusun berdasarkan evaluasi masalah nyata dalam pengembangan antarmuka Webix UI. Seluruh pengembang dan AI Assistant **WAJIB** mematuhi pedoman ini agar bug fatal (seperti UI macet, tombol tidak merespon, layout pecah, atau error `is not a function`) tidak pernah terjadi lagi.

---

## 1. PENGAMBILAN & ITERASI DATA KOMPONEN (DATASTORE ITERATION)

### ❌ KESALAHAN FATAL:
Memanggil method `.each()` langsung pada objek view component:
```javascript
// SALAH BESAR - Menyebabkan "TypeError: cartTable.each is not a function"
const cartTable = $$("cart_grid");
cartTable.each(function(row) { ... }); 
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

#### Pilihan A: Menggunakan `.serialize()` (SANGAT DIREKOMENDASIKAN)
Metode ini mengonversi seluruh data tabel/list menjadi array JavaScript murni:
```javascript
const cartTable = $$("cart_grid");
const items = cartTable.serialize(); // Mengembalikan Array murni: [ { id: "...", qty: 1 }, ... ]

for (let i = 0; i < items.length; i++) {
  const row = items[i];
  console.log(row.id, row.qty);
}
```

#### Pilihan B: Menggunakan `.data.each()`
Jika ingin menggunakan iterasi internal DataStore Webix:
```javascript
$$("cart_grid").data.each(function(row) {
  console.log(row.id, row.qty);
});
```

#### Pilihan C: Menggunakan `.eachRow()`
```javascript
$$("cart_grid").eachRow(function(rowId) {
  const row = $$("cart_grid").getItem(rowId);
  console.log(row);
});
```

---

## 2. EVENT HANDLING (KLIK PADA ELEMEN DATA)

### ❌ KESALAHAN FATAL:
Menempelkan inline HTML `onclick="..."` di dalam string template Webix:
```javascript
// SALAH - Sering gagal akibat event bubbling Webix atau string quote escaping
template: `<div class="card" onclick="addProduct('${obj.id}')">...</div>`
```

### ✅ CARA YANG BENAR (BEST PRACTICE):

#### A. Pada Dataview & List: Gunakan Event `onItemClick`
```javascript
{
  view: "dataview",
  id: "catalog_dataview",
  select: false,
  type: {
    template: `<div class="card">...</div>` // Murni HTML tanpa onclick
  },
  on: {
    onItemClick: function(id) {
      const item = this.getItem(id); // Langsung mendapatkan objek data yang diklik
      if (item) {
        addProductToCart(item);
      }
    }
  }
}
```

#### B. Pada Datatable: Gunakan Properti `onClick` Webix
Untuk tombol inline di dalam kolom tabel (`+`, `-`, tombol hapus `✕`):
```javascript
// 1. Di kolom Datatable, gunakan nama class CSS penanda:
columns: [
  {
    id: "qty",
    header: "QTY",
    template: `
      <button class="btn-qty btn-qty-minus">-</button>
      <span>#qty#</span>
      <button class="btn-qty btn-qty-plus">+</button>
    `
  },
  {
    id: "del",
    header: "",
    template: `<span class="btn-del-item">✕</span>`
  }
],
// 2. Pasang handler di properti onClick datatable:
onClick: {
  "btn-qty-minus": function(event, cell) {
    updateCartQty(cell.row, -1);
    return false; // Mencegah row selection
  },
  "btn-qty-plus": function(event, cell) {
    updateCartQty(cell.row, 1);
    return false;
  },
  "btn-del-item": function(event, cell) {
    deleteCartItem(cell.row);
    return false;
  }
}
```

---

## 3. ATURAN TATA LETAK & DIMENSI (LAYOUT SIZING)

### ❌ KESALAHAN FATAL:
Menulis persentase string pada kolom layout:
```javascript
// SALAH - Menyebabkan Webix Crash: "size is not number $layout2"
cols: [
  { width: "55%", rows: [...] },
  { width: "45%", rows: [...] }
]
```

### ✅ CARA YANG BENAR (BEST PRACTICE):
Gunakan rasio `gravity` untuk membagi proporsi layar atau angka integer (piksel):
```javascript
cols: [
  { gravity: 55, rows: [...] }, // 55% proporsi layar
  { view: "resizer", width: 1 },
  { gravity: 45, rows: [...] }  // 45% proporsi layar
]
```
* **Ukuran Tetap:** Gunakan angka murni integer (`height: 52`, `width: 400`). **JANGAN** tulis `"52px"` atau `"400px"`.

---

## 4. CONTAINER VIEWPORT & MENCEGAH ELEMEN HILANG

### Masalah:
Komponen Datatable tanpa pembatas tinggi dapat memanjang ke bawah dan mendorong kotak Grand Total serta tombol Checkout keluar dari layar (`100vh` dengan `overflow: hidden`).

### ✅ CARA YANG BENAR (BEST PRACTICE):
1. Berikan `scroll: "y"` pada Datatable agar tabel memiliki scrollbar vertikal mandiri.
2. Bungkus elemen ringkasan bawah (Voucher, Grand Total, Tombol Bayar) di dalam kontainer dengan tinggi tetap (`height: 220`).
```javascript
rows: [
  // Datatable fleksibel dengan scroll internal
  {
    view: "datatable",
    id: "cart_grid",
    scroll: "y"
  },
  // Container bawah tetap kokoh terlihat di layar
  {
    height: 220,
    rows: [
      { id: "box_voucher", height: 38, ... },
      { id: "box_grand_total", height: 64, ... },
      { view: "button", id: "btn_bayar", height: 52, ... }
    ]
  }
]
```

---

## 5. PEMBARUAN NILAI REAKTIF PADA WEBIX

### ❌ KESALAHAN FATAL:
Hanya mengandalkan `document.getElementById(...)` pada template Webix. Jika komponen di-render ulang oleh Webix, elemen DOM bisa terlepas dari referensi JavaScript.

### ✅ CARA YANG BENAR (BEST PRACTICE):
Gunakan template function dengan ID komponen Webix, lalu panggil `.refresh()`:
```javascript
// 1. Definisikan komponen Webix dengan ID dan fungsi template:
{
  id: "box_grand_total",
  height: 64,
  borderless: true,
  template: function() {
    const total = currentCalculation ? currentCalculation.grand_total : 0;
    return `
      <div class="grand-total-container">
        <span class="grand-total-tag">GRAND TOTAL</span>
        <span id="disp-grand-total-val" class="grand-total-number">${formatRupiah(total)}</span>
      </div>
    `;
  }
}

// 2. Saat data berubah di JavaScript, panggil refresh:
currentCalculation = responseData;
if ($$("box_grand_total")) {
  $$("box_grand_total").refresh();
}
```

---

## 6. INTEGRASI API, JWT, & TOKEN EXCEPTION HANDLING

1. **Format Header:** Semua fetch wajib mengirimkan:
   ```javascript
   headers: {
     "Authorization": "Bearer " + token,
     "Content-Type": "application/json"
   }
   ```
2. **Handling Token Tidak Sah / Kadaluarsa:**
   Backend Flask-JWT-Extended mengembalikan:
   * `401 Unauthorized`: Token hilang atau telah kadaluarsa (*expired*).
   * `422 Unprocessable Entity`: Token korup, string dummy, atau salah format.
   
   Frontend **WAJIB** mengecek keduanya:
   ```javascript
   if (response.status === 401 || response.status === 422) {
     localStorage.clear();
     webix.alert({
       title: "Sesi Tidak Valid",
       text: "Sesi otentikasi tidak valid atau telah berakhir. Silakan login kembali.",
       type: "alert-warning"
     }).then(() => {
       window.location.href = "login.html";
     });
     return null;
   }
   ```

---

## 7. CHECKLIST SEBELUM MERILIS HALAMAN WEBIX

- [ ] Tidak ada lagi pemanggilan `datatable.each(...)`. Selalu gunakan `cartTable.serialize()` atau `cartTable.data.each(...)`.
- [ ] Tidak ada `onclick` inline di template dataview/datatable. Gunakan `onItemClick` atau properti `onClick`.
- [ ] Tidak ada `width: "xx%"` pada `cols: [...]`. Selalu gunakan `gravity: xx`.
- [ ] Datatable dinamis selalu memiliki `scroll: "y"` dan container aksi di bawahnya memiliki `height` tetap.
- [ ] Nilai nominal Rupiah selalu diformat rapi dengan `formatRupiah()`.
- [ ] Respon API diverifikasi kelengkapannya sebelum memanggil fungsi berikutnya.
