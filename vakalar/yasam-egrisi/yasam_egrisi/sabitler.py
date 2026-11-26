"""Vakanın değişmez sabitleri (kollar, test sezonları, yollar, maruziyet dilimleri)."""

# Ölçülen iki test sezonu (markdown vakasıyla aynı)
TEST_SEZONLARI = ("AW24", "SS25")

# Karşılaştırılan kollar (E0 taban çizgisi; E2a/E2b iki maruziyet kolu)
KOLLAR = ("E0", "E1", "E2a", "E2b", "E3")
# Parasal ölçüt kolları (spec §8 R5): iki düzeltme adayı **birlikte** koşar, çünkü doğruluk ölçütleri
# ikisini aynı sıraya koymuyor (E2b simetrik ölçüde, E2a geç evre ve kuyrukta iyi); hangisinin kararı
# iyileştirdiğini yalnız para söyler. Burası tek doğruluk kaynağıdır: `olcutler.KOLLAR` bunu yeniden
# dışa verir, `oyun.para_izgarasi` bunu koşar. E0 para kolu değildir (naif yol, yayımlanacak öneri değil).
PARA_KOLLARI = ("E1", "E2a", "E2b", "E3")

TUKETICI = "opt"      # eğriyi tüketen markdown kolu
KONTROL = "kural"     # taban çizgisi markdown kolu

YOLLAR = (0, 1, 2, 3, 4)

MARUZIYET_DILIM = 4   # maruziyet dilim sayısı; E2a en alt dilimi kullanır
# Bir dilim bağı için en az eşleşmiş stoklu hücre-gün. Markdown `YASAM_ESIGI` ile aynı değerdir;
# bilerek ayrı sabit: markdown'ınki değişse bu vakanın ölçümü kendiliğinden kaymasın.
MARUZIYET_ESIGI = 200
