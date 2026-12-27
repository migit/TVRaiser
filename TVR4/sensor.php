<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');

function respond(int $status, array $payload): never
{
    http_response_code($status);
    echo json_encode($payload, JSON_THROW_ON_ERROR);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    header('Allow: POST');
    respond(405, ['error' => 'method_not_allowed']);
}

// Guard against oversized bodies before reading into memory.
$maxBytes = 4096;
$contentLength = isset($_SERVER['CONTENT_LENGTH']) ? (int) $_SERVER['CONTENT_LENGTH'] : 0;
if ($contentLength > $maxBytes) {
    respond(413, ['error' => 'payload_too_large']);
}

$rawBody = file_get_contents('php://input', false, null, 0, $maxBytes + 1);
if ($rawBody === false || strlen($rawBody) > $maxBytes) {
    respond(413, ['error' => 'payload_too_large']);
}

// 1. Constant-time device token authentication.
$expectedToken = getenv('TVRAISER_DEVICE_TOKEN') ?: '';
$providedToken = $_SERVER['HTTP_X_DEVICE_TOKEN'] ?? '';

if (
    $expectedToken === ''
    || !is_string($providedToken)
    || $providedToken === ''
    || !hash_equals($expectedToken, $providedToken)
) {
    respond(401, ['error' => 'unauthorized']);
}

// 2. Parse URL-encoded or JSON body cleanly.
$contentType = strtolower(trim(explode(';', $_SERVER['CONTENT_TYPE'] ?? '')[0]));
$data = [];

if ($contentType === 'application/json') {
    try {
        $decoded = json_decode($rawBody, true, 4, JSON_THROW_ON_ERROR);
    } catch (JsonException) {
        respond(400, ['error' => 'invalid_json']);
    }
    if (!is_array($decoded)) {
        respond(400, ['error' => 'invalid_payload']);
    }
    $data = $decoded;
} else {
    parse_str($rawBody, $data);
}

// 3. Validate device_id (optional fallback for single-device setups) and bounds.
$deviceIdRaw = $data['device_id'] ?? 'coffee-esp32-1';
if (!is_string($deviceIdRaw) || !preg_match('/^[a-zA-Z0-9_-]{1,64}$/', $deviceIdRaw)) {
    respond(400, ['error' => 'invalid_device_id']);
}

$tempRaw  = filter_var($data['temp'] ?? null, FILTER_VALIDATE_FLOAT);
$levelRaw = filter_var($data['level'] ?? null, FILTER_VALIDATE_INT);

if ($tempRaw === false || !is_finite($tempRaw) || $tempRaw < -20.0 || $tempRaw > 150.0) {
    respond(422, ['error' => 'temp_out_of_range', 'allowed' => [-20.0, 150.0]]);
}

if ($levelRaw === false || $levelRaw < 0 || $levelRaw > 100) {
    respond(422, ['error' => 'level_out_of_range', 'allowed' => [0, 100]]);
}

// 4. Connect with PDO (exceptions + emulated prepares disabled).
$dbHost = getenv('TVRAISER_DB_HOST') ?: 'db';
$dbPort = getenv('TVRAISER_DB_PORT') ?: '3306';
$dbName = getenv('TVRAISER_DB_NAME') ?: 'tvraiser';
$dbUser = getenv('TVRAISER_DB_USER') ?: '';
$dbPass = getenv('TVRAISER_DB_PASS') ?: '';

if ($dbUser === '') {
    error_log('TVRaiser sensor.php: missing TVRAISER_DB_USER');
    respond(500, ['error' => 'server_misconfigured']);
}

try {
    $dsn = sprintf('mysql:host=%s;port=%s;dbname=%s;charset=utf8mb4', $dbHost, $dbPort, $dbName);
    $pdo = new PDO($dsn, $dbUser, $dbPass, [
        PDO::ATTR_ERRMODE            => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES   => false,
    ]);

    // Derive a non-reversible key ID for auditing without storing raw secrets.
    $tokenFingerprint = hash('sha256', $providedToken);

    $stmt = $pdo->prepare(
        'INSERT INTO sensor_readings (device_id, temp_c, level_pct, token_sha256, recorded_at)
         VALUES (:device_id, :temp_c, :level_pct, :token_sha256, UTC_TIMESTAMP())'
    );

    $stmt->execute([
        ':device_id'    => $deviceIdRaw,
        ':temp_c'       => round($tempRaw, 2),
        ':level_pct'    => $levelRaw,
        ':token_sha256' => $tokenFingerprint,
    ]);

    respond(201, [
        'status'      => 'recorded',
        'id'          => (int) $pdo->lastInsertId(),
        'device_id'   => $deviceIdRaw,
        'temp_c'      => round($tempRaw, 2),
        'level_pct'   => $levelRaw,
    ]);
} catch (PDOException $e) {
    error_log('TVRaiser DB error: ' . $e->getMessage());
    respond(500, ['error' => 'database_error']);
}
