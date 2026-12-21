# Modelleme kılavuzu

Kasayı **istediğin araçla** modellemek için: OpenSCAD, CadQuery/build123d, FreeCAD,
Blender, Onshape, Fusion ya da ajanın bağlı olduğu herhangi bir MCP aracı. Kılavuz araçtan
bağımsızdır. Bütün araçlar aynı ölçü dosyasından çalışır, böylece hangi araç kullanılırsa
kullanılsın kasa elektronikle uyuşur.

Ajan için kural: modelleme aracı değişebilir, **ölçülerin kaynağı değişmez**. Ölçüler
`bom.json` içindeki `enclosure` bloğundan ve `enclosure.py`'den gelir. Modelde elle ölçü
değiştirilmez.

## İçindekiler
1. Akış
2. Ölçü sözleşmesi (`model.json`)
3. MCP aracını seçmek
4. Modelleme sırası (her araçta aynı)
5. Araçlara göre ipuçları
6. Doğrulama kontrol listesi
7. Dışa aktarma
8. Proje dosyasına kayıt
9. Herhangi bir MCP aracına verilecek görev şablonu

---

## 1. Akış

```
bom.json (+ enclosure bloğu)
   │  python <SKILL>/scripts/enclosure.py bom.json            → kontrol: FAIL kalmamalı
   │  python <SKILL>/scripts/enclosure.py bom.json --geometry enclosure/model.json
   ▼
model.json  ── tek ölçü kaynağı
   │  seçilen MCP aracı / CAD programı (bölüm 3-5)
   ▼
model (kaynak dosya) → doğrulama (bölüm 6) → STL/3MF/STEP/DXF (bölüm 7)
   │
   ▼
maker-project.md → Enclosure bölümü (bölüm 8) → maker onayı → baskı/kesim
```

1. `enclosure.py` FAIL vermeden çalışmadan modellemeye başlama. Isı, malzeme ve radyo
   sorunları modelle düzelmez.
2. `--geometry` ile `model.json` üret. Ölçü değişecekse (ölçülen modül, yeni konnektör)
   önce `bom.json`'u değiştir, sonra `model.json`'u yeniden üret.
3. Modeli bölüm 4'teki sırayla kur. Her adımda bir ölçüyü kontrol et.
4. Bölüm 6'daki listeyle doğrula, sonra dışa aktar.
5. Maker'a ölçüleri ve bir görüntü göster. Baskı ya da kesim malzeme ve zaman harcar, bu
   yüzden bu bir **sorma** adımıdır (flow rules §1).

Hiç modelleme aracı yoksa `enclosure.py bom.json --scad enclosure/box.scad` aynı ölçülerle
hazır bir OpenSCAD dosyası yazar. Maker bunu OpenSCAD'de açıp STL'ye çevirebilir.

## 2. Ölçü sözleşmesi (`model.json`)

Bütün sayılar **mm**. Orijin, gövdenin **dış, alt, sol, ön köşesi**: X uzunluk boyunca, Y
ön duvardan (y=0) arka duvara, Z yukarı (zeminin dış yüzü z=0). Kapak ayrı bir parçadır:
kendi Z=0'ı kapağın dış yüzüdür, X/Y gövdeyle aynıdır.

| Alan | İçerik |
|---|---|
| `box.outer` / `box.inner` | Dış ve iç ölçü [L, W, H]. `outer` yüksekliği kapak plakasını da içerir. |
| `box.body_height` | Açık gövdenin yüksekliği (zemin + iç yükseklik). |
| `box.wall`, `box.floor`, `box.corner_radius` | Duvar ve zemin kalınlığı, dış köşe yarıçapı. |
| `lid.plate` | Kapak plakası [L, W, kalınlık]. |
| `lid.lip_depth`, `lid.lip_wall`, `lid.fit_clearance` | Kapağın gövdeye giren dudağı: derinlik, et kalınlığı, iç duvarla boşluk. Dudağın dış ölçüsü = iç ölçü − 2 × boşluk. |
| `lid.screw_holes[]` | Kapaktaki vida delikleri (merkez X/Y, çap). |
| `corner_posts[]` | Kapak vidaları için köşe direkleri: `base_center`, çap `d`, `screw_hole_d`, `height`. |
| `standoffs[]` | Kart ayakları: `for`, `base_center`, `outer_d`, `hole_d`, `height`, `source`. `source` "corner guess" diyorsa delik yerleri tahmindir: kartı ölç. |
| `openings[]` | Açıklıklar: `type`, `part` (box/lid), `wall`, `center` [x,y,z], `axis` (deliğin eksenini veren x/y/z), `shape` round (`d`) veya rect (`w` yatay, `h` dikey). |
| `vents[]` | Havalandırma yarıkları: duvar, adet, yarık eni/boyu, aralık, ilk yarığın Y'si, alt Z. |
| `parts[]` | Modüllerin yerleşimi: `footprint_origin` (ayakların üstü), `size` [L, W, H]. Çakışma kontrolü ve görsel için; kasaya eklenmez. |
| `print` | Süreç, malzeme, FDM boşluğu, baskı yönü. |

`openings[].center` duvarın **dış yüzünde** durur. Kesme gövdesini eksen boyunca duvarın her
iki yanına taşacak kadar uzun yap (en az 4 × duvar kalınlığı) ki duvar temiz delinsin.

## 3. MCP aracını seçmek

Ajan önce hangi araçların bağlı olduğuna bakar (araç listesi veya tool search) ve aşağıdaki
türlerden hangisi olduğunu belirler. Belirli bir paket adı varsayma. Aracın kendi
açıklamasından ne yapabildiğini oku.

| Araç türü | Örnek | Uygunluk | Dikkat |
|---|---|---|---|
| Kod tabanlı katı modelleme | OpenSCAD, CadQuery, build123d, FreeCAD Python | En iyisi: parametrik, tekrar üretilebilir, ölçü kesin | Ajan kodu yazar, araç çalıştırır. Kod dosyasını projeye kaydet. |
| Bulut / özellik ağaçlı CAD | Onshape, Fusion | İyi: parametrik değişkenler, STEP çıktısı | Değişkenleri `model.json`'dan tanımla. Taslakları doğru yüze çiz. |
| Mesh / sahne aracı | Blender | Olur: görsel ve STL için | Birimi mm yap. Boolean'lardan sonra manifold kontrolü şart. Ölçüler kolay kayar. |
| 2B vektör | Inkscape, SVG/DXF üreten araçlar | Lazer kesim panelleri, delme şablonu | Ölçek 1:1, birim mm, kerf payı. |
| Araç yok | — | `enclosure.py --scad` | Maker OpenSCAD'de açar. |

Birden fazla araç varsa: önce kod tabanlı araç, sonra özellik ağaçlı CAD, en son mesh aracı.
Maker belli bir aracı istiyorsa onu kullan.

## 4. Modelleme sırası (her araçta aynı)

Her adımdan sonra o adımın ölçüsünü oku ve `model.json` ile karşılaştır. Hatayı en erken
adımda yakalamak, sonradan tüm modeli düzeltmekten ucuzdur.

1. **Değişkenler:** `model.json`'daki sayıları aracın değişkenleri/parametreleri olarak tanımla.
2. **Gövde:** dış ölçü `[outer L, outer W, body_height]`, köşe yarıçapı `corner_radius`.
3. **İç boşluk:** `wall` kadar içeriden, `floor` kadar yukarıdan, üstü açık. Kontrol: iç ölçü.
4. **Köşe direkleri:** `corner_posts[]` (silindir + vida deliği).
5. **Kart ayakları:** `standoffs[]`.
6. **Açıklıklar:** `openings[]` içinde `part = box` olanlar. Yuvarlakta silindir, dikdörtgende
   kutu kes. Eksen `axis` yönünde olmalı. Dikdörtgende `w` yatay, `h` dikey.
7. **Havalandırma:** `vents[]`.
8. **Kapak:** `lid.plate`, altına dudak (`lip_depth`, `lip_wall`, `fit_clearance`), vida
   delikleri `lid.screw_holes[]`, `part = lid` açıklıkları.
9. **Yerleşim kontrolü (isteğe bağlı):** `parts[]` kutularını geçici olarak ekle. Hiçbiri
   duvara, direğe veya birbirine çarpmamalı, kapağın altında kalmalı. Sonra kaldır.

## 5. Araçlara göre ipuçları

**OpenSCAD:** `difference()` ile gövdeden kes. `rotate([0,90,0])` X'i Z'ye çevirir, yani yan
duvardaki dikdörtgende `cube([h, w, derinlik])` yaz ki `w` yatay kalsın. `rotate([90,0,0])`
ön/arka duvar içindir. Yuvarlaklar için `$fn = 40` ve üstü kullan.

**CadQuery / build123d:** Gövdeyi kutudan kur, iç boşluğu ayrı bir katıyla çıkar (`shell`
yerine çıkarma daha öngörülebilir). Açıklıkları `model.json` merkezine konumlanmış katı
olarak kesip sırayla `cut` et. STEP ve STL'yi aynı katıdan çıkar.

**FreeCAD (Python):** `Part.makeBox`, `Part.makeCylinder`, `cut`, `fuse`. Değişkenler için
Spreadsheet kullan, böylece maker ölçüyü sonradan tek hücreden değiştirebilir.

**Blender:** Scene → Units: Metric, Unit Scale 0.001, Length mm. Her boolean değiştiriciyi
uyguladıktan sonra 3D Print Toolbox ile manifold ve kalınlık kontrolü yap. Ölçüleri sayısal
gir, sürükleyerek yerleştirme.

**Onshape / Fusion:** `model.json` değerlerini değişken (variable/parameter) olarak tanımla.
Açıklıkları ilgili duvarın yüzüne taslak çizip extrude-cut yap. Kapağı ayrı part olarak
kur, STEP ve STL ver.

**Lazer kesim (2B):** Her duvarı ayrı panel olarak çiz: dış ölçü, parmak geçmeler, o duvarın
açıklıkları (panelin kendi 2B koordinatında). Malzeme kalınlığı = `wall`, kerf 0,1–0,2 mm.
Bir kutu üreteci (boxes.py, MakerCase) kullanılıyorsa iç ölçüyü ver, açıklıkları sonradan ekle.

**Hazır kutu (stock):** Model yerine 1:1 **delme şablonu** üret: duvarın düz görünümü, delik
merkezleri artı işaretli, çapları yazılı, kenarında 50 mm'lik ölçek çizgisi. Maker çıktıyı
cetvelle ölçüp doğruladıktan sonra kullanır.

## 6. Doğrulama kontrol listesi

Ajan bunları aracın ölçüm/bilgi fonksiyonlarıyla kontrol eder ve sonuçları yazar.
Tolerans ±0,1 mm (ölçü), ±0,5 mm (konum).

- [ ] Gövdenin sınır kutusu = `[outer L, outer W, body_height]`
- [ ] İç ölçü = `box.inner`
- [ ] Her `openings[]` kaydı modelde var, merkezi ve ölçüsü doğru, doğru duvarda
- [ ] Her `standoffs[]` ve `corner_posts[]` yerinde. `corner guess` olan ayaklar maker'a soruldu
- [ ] Kapak dudağının dış ölçüsü = iç ölçü − 2 × `fit_clearance`
- [ ] Model kapalı (watertight/manifold), sıfır kalınlıkta yüz yok
- [ ] En ince duvar ≥ `wall` (FDM'de ≥ 1,2 mm)
- [ ] `parts[]` kutuları hiçbir yere çarpmıyor, en uzun parça + kablo kapağın altına sığıyor
- [ ] USB açıklığı kartın USB ucunun hizasında
- [ ] Bir görüntü alındı (render/ekran görüntüsü) ve maker'a gösterildi

Bir madde tutmazsa modeli değil önce nedenini düzelt. Araç hatasıysa modeli düzelt. Ölçü
yanlışsa `bom.json`'u düzeltip `model.json`'u yeniden üret. Modelle `model.json`
uyuşmuyorsa bu bir uyumsuzluktur: Mismatch log'a `part↔enclosure` olarak yaz.

## 7. Dışa aktarma

| Süreç | Dosya | Not |
|---|---|---|
| FDM baskı | `enclosure/box.stl`, `enclosure/lid.stl` (veya `.3mf`) | Gövde ağzı yukarı, kapak düz. Ayrı dosyalar. |
| CAD paylaşımı | `enclosure/enclosure.step` | Başka CAD araçlarında düzenlenebilir. |
| Lazer kesim | `enclosure/panels.svg` veya `.dxf` | 1:1, mm, kesim ve gravür ayrı renk/katman. |
| Hazır kutu | `enclosure/drill_template.pdf` veya `.svg` | 1:1, ölçek çizgisiyle. |
| Kaynak | aracın kendi dosyası (`.scad`, `.py`, `.FCStd`, `.blend`, bağlantı) | Sonradan değiştirmek için mutlaka sakla. |

## 8. Proje dosyasına kayıt

`maker-project.md` → `Enclosure` bölümüne şunları ekle:

```
- Modelleme aracı: <araç adı / MCP aracı>, kaynak: enclosure/<dosya>
- Ölçü kaynağı: enclosure/model.json (enclosure.py --geometry, <tarih>)
- Doğrulama: sınır kutusu ✓, açıklıklar 5/5 ✓, manifold ✓, ayaklar: 4 tahmin → maker ölçtü
- Çıktılar: enclosure/box.stl, enclosure/lid.stl
```

Sonra P5 akışına devam et: maker onayı, baskı/kesim, kapak kapalı sığma testi, kutu içinde
kabul testi (SKILL.md → Gate P5).

## 9. Herhangi bir MCP aracına verilecek görev şablonu

Ajan, seçtiği araca görevi bu sırayla verir (doğal dil ya da aracın kod girdisi olarak):

```
Birim mm. Orijin gövdenin dış alt-sol-ön köşesi; X uzunluk, Y önden arkaya, Z yukarı.
1) Gövde: <outer L> × <outer W> × <body_height>, köşe yarıçapı <r>.
2) İçini boşalt: duvar <wall>, zemin <floor>, üst açık.
3) Köşe direkleri: <corner_posts listesi>.
4) Kart ayakları: <standoffs listesi>.
5) Açıklıkları kes: <openings, part=box>.
6) Havalandırma: <vents>.
7) Kapak: plaka <lid.plate>, dudak <lip_depth>/<lip_wall>, boşluk <fit_clearance>,
   vida delikleri <screw_holes>, açıklıklar <openings, part=lid>.
8) Gövdeyi ve kapağı ayrı ayrı <format> olarak dışa aktar.
Her adımdan sonra sınır kutusunu bildir.
```

Araç bir adımı yapamıyorsa (ör. yuvarlatma yoksa) o adımı atla, raporda belirt ve
eksik özelliği maker'a söyle. Ölçüyü uydurma.
