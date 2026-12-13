<?php
mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
$msg = '';

if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_FILES['csv']) && $_FILES['csv']['error'] === UPLOAD_ERR_OK) {
    $db = new mysqli('localhost', 'root', '', 'ayuvora');
    // Re-uploading the same report updates it instead of adding a duplicate
    $stmt = $db->prepare('INSERT INTO reports (report_date, hospital, area, symptom, cases)
        VALUES (?, ?, ?, ?, ?) ON DUPLICATE KEY UPDATE cases = VALUES(cases)');

    $file = fopen($_FILES['csv']['tmp_name'], 'r');
    fgetcsv($file, null, ',', '"', ''); // skip header row
    $saved = $skipped = 0;

    while (($row = fgetcsv($file, null, ',', '"', '')) !== false) {
        if (count($row) !== 5) { $skipped++; continue; }
        [$date, $hospital, $area, $symptom, $cases] = array_map('trim', $row);
        $d = DateTime::createFromFormat('Y-m-d', $date);
        if (!$d || $d->format('Y-m-d') !== $date || !ctype_digit($cases)
            || $hospital === '' || $area === '' || $symptom === '') { $skipped++; continue; }
        $n = (int)$cases;
        $stmt->bind_param('ssssi', $date, $hospital, $area, $symptom, $n);
        $stmt->execute();
        $saved++;
    }
    fclose($file);
    $msg = "Saved $saved rows, skipped $skipped invalid rows.";
}
?>
<!doctype html>
<meta charset="utf-8">
<title>Upload reports</title>
<h2>Upload daily reports</h2>
<p>CSV columns: date (YYYY-MM-DD), hospital, area, symptom, cases</p>
<form method="post" enctype="multipart/form-data">
  <input type="file" name="csv" accept=".csv" required>
  <button>Upload</button>
</form>
<p><?= htmlspecialchars($msg) ?></p>
