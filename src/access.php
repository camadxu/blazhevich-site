<?php
declare(strict_types=1);

// Доступ только к нотам из «Трудов». Не используем список и сессию /library/.
ini_set('display_errors', '0');
header('Cache-Control: private, no-store');
header('X-Robots-Tag: noindex, nofollow');
header('X-Content-Type-Options: nosniff');
if (realpath($_SERVER['SCRIPT_FILENAME']) === __FILE__) {
    http_response_code(404);
    exit;
}

function english(): bool
{
    return ($_GET['lang'] ?? '') === 'en';
}

function tr(string $ru, string $en): string
{
    return english() ? $en : $ru;
}

function form(int $status = 200, string $message = ''): void
{
    http_response_code($status);
    header('Content-Type: text/html; charset=utf-8');
    $pending = isset($_SESSION['challenge']);
    $title = $pending ? tr('Проверьте почту', 'Check your email') : tr('Доступ к нотам', 'Sheet music access');
    $csrf = $_SESSION['csrf'];
    session_write_close();
    ?>
<!doctype html>
<html lang="<?= tr('ru', 'en') ?>"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= $title ?> — Blazhevich</title>
<style>
body{margin:0;background:#e8dbbf;color:#2b2318;font:18px/1.5 Georgia,"Times New Roman",serif}
main{max-width:30rem;margin:9vh auto;padding:0 1.25rem}a{color:#594326}h1{font-size:1.8rem;line-height:1.15;margin:1.2em 0 .5em}
input,button{box-sizing:border-box;width:100%;font:inherit;color:inherit;background:#fff9ee;border:1px solid #857253;padding:.6em .75em;display:block;margin:.4em 0 .9em}
button{background:#483820;color:#fff9ee;cursor:pointer}button[name=reset]{color:#594326;background:none;border:none;text-decoration:underline;padding:0}
small{display:block;font-size:.9em}p[role=alert]{border-left:3px solid #812d1a;padding:.5em .75em;background:#f4ecd8}
</style></head><body><main>
<a href="<?= tr('../works.html', '../en/works.html') ?>">← <?= tr('Труды Блажевича', 'Works by Blazhevich') ?></a>
<h1><?= $title ?></h1>
<?php if ($message !== ''): ?><p role="alert"><?= $message ?></p><?php endif ?>
<form method="post">
<input type="hidden" name="csrf" value="<?= $csrf ?>">
<?php if ($pending): ?>
<p><?= tr('Введите шесть цифр из письма. Код действует 10 минут. Если письма нет, проверьте папку «Спам».', 'Enter the six digits from the email. The code expires in 10 minutes. If you can’t find the email, check your spam folder.') ?></p>
<label><?= tr('Код из письма', 'Email code') ?><input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required></label>
<button><?= tr('Открыть PDF', 'Open PDF') ?></button>
<button name="reset" value="1" formnovalidate><?= tr('Изменить адрес или запросить новый код', 'Change email or request another code') ?></button>
<?php else: ?>
<p><?= tr('Подтвердите почту один раз, чтобы открыть все PDF в «Трудах» в этом браузере. Пароль не нужен.', 'Verify your email once to open all PDFs in Works in this browser. No password needed.') ?></p>
<label><?= tr('Электронная почта', 'Email address') ?><input name="email" type="email" autocomplete="email" maxlength="254" required></label>
<button><?= tr('Получить код', 'Send code') ?></button>
<small><?= tr('Адрес нужен для отправки кода и защиты от повторных запросов. Без рассылок. Для доступа используется временный файл cookie.', 'We use your email to send the code and limit repeat requests. No mailing list. Access requires a temporary cookie.') ?></small>
<?php endif ?>
</form></main></body></html>
    <?php
    exit;
}

function post_value(string $key): string
{
    return is_string($_POST[$key] ?? null) ? trim($_POST[$key]) : '';
}

function verify_code(): void
{
    $challenge = $_SESSION['challenge'];
    if (--$_SESSION['challenge']['left'] <= 0) {
        unset($_SESSION['challenge']);
    }
    $code = post_value('code');
    if (!preg_match('/^[0-9]{6}$/D', $code) || !password_verify($code, $challenge['hash'])) {
        form(422, isset($_SESSION['challenge'])
            ? tr('Неверный код. Попробуйте ещё раз.', 'Incorrect code. Try again.')
            : tr('Попытки закончились. Запросите новый код.', 'Too many attempts. Request a new code.'));
    }
    if (!session_regenerate_id(true)) {
        form(503, tr('Не удалось открыть сессию.', 'Could not start a session.'));
    }
    $_SESSION = ['scores_until' => time() + 86400];
}

// Один небольшой журнал вне сайта. Общий для всех сессий, включая новые cookie.
function reserve_mail(string $email): bool
{
    $path = sys_get_temp_dir() . '/blz-scores-' . hash('sha256', __DIR__);
    $mask = umask(0077);
    $log = fopen($path, 'c+');
    umask($mask);
    if (!$log || !flock($log, LOCK_EX)) {
        throw new RuntimeException();
    }
    try {
        $now = time();
        $address = hash('sha256', strtolower($email));
        $ip = hash('sha256', $_SERVER['REMOTE_ADDR']);
        $entries = [];
        $sameEmail = $sameIp = 0;
        while (($row = fgets($log)) !== false) {
            [$when, $recipient, $sender] = explode(' ', trim($row));
            if ($when <= $now - 3600) {
                continue;
            }
            if ($recipient === $address && ($when > $now - 60 || ++$sameEmail >= 4)) {
                return false;
            }
            if ($sender === $ip && ++$sameIp >= 12) {
                return false;
            }
            $entries[] = $row;
        }
        if (count($entries) >= 100) {
            return false;
        }
        $data = implode('', $entries) . "$now $address $ip\n";
        if (!rewind($log) || !ftruncate($log, 0) || fwrite($log, $data) !== strlen($data) || !fflush($log)) {
            throw new RuntimeException();
        }
        return true;
    } finally {
        fclose($log);
    }
}

function request_code(): void
{
    $email = post_value('email');
    if (strlen($email) > 254 || preg_match('/[\r\n]/', $email) || !filter_var($email, FILTER_VALIDATE_EMAIL)) {
        form(422, tr('Проверьте адрес почты.', 'Check your email address.'));
    }
    try {
        $allowed = reserve_mail($email);
    } catch (Throwable $error) {
        form(503, tr('Отправка временно недоступна.', 'Email is temporarily unavailable.'));
    }
    if (!$allowed) {
        form(429, tr('Слишком много запросов. Повторите не раньше чем через минуту.', 'Too many requests. Wait at least a minute before trying again.'));
    }
    $code = sprintf('%06d', random_int(0, 999999));
    $message = tr("Код для доступа к нотам: $code\r\nДействует 10 минут. Если вы не запрашивали код, проигнорируйте письмо.",
                  "Your sheet music code: $code\r\nValid for 10 minutes. If you did not request a code, ignore this email.");
    $headers = "From: Blazhevich <noreply@blazhevich.tech>\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8";
    if (!function_exists('mail') || !@mail($email, 'Blazhevich | ' . tr('=?UTF-8?B?' . base64_encode('Код доступа') . '?=', 'Access code'), $message, $headers)) {
        form(503, tr('Не удалось отправить письмо. Попробуйте позже.', 'Could not send email. Please try later.'));
    }
    $_SESSION['challenge'] = ['hash' => password_hash($code, PASSWORD_DEFAULT), 'expires' => time() + 600, 'left' => 5];
}

function send_score(string $file, int $offset): void
{
    $local = PHP_SAPI === 'cli-server' && in_array($_SERVER['REMOTE_ADDR'], ['127.0.0.1', '::1'], true);
    if (!$local && (empty($_SERVER['HTTPS']) || $_SERVER['HTTPS'] === 'off')) {
        http_response_code(403);
        exit('HTTPS required');
    }
    $method = $_SERVER['REQUEST_METHOD'];
    if (!in_array($method, ['GET', 'HEAD', 'POST'], true)) {
        header('Allow: GET, HEAD, POST');
        http_response_code(405);
        exit;
    }
    session_name('BLZscores');
    session_cache_limiter('');
    session_set_cookie_params(['path' => '/files/', 'secure' => !$local, 'httponly' => true, 'samesite' => 'Lax']);
    if (!session_start(['use_strict_mode' => 1, 'use_only_cookies' => 1, 'use_trans_sid' => 0])) {
        http_response_code(503);
        exit;
    }
    $_SESSION['csrf'] = $_SESSION['csrf'] ?? bin2hex(random_bytes(24));
    if (isset($_SESSION['challenge']) && $_SESSION['challenge']['expires'] <= time()) {
        unset($_SESSION['challenge']);
    }
    if ($method === 'POST') {
        if (!hash_equals($_SESSION['csrf'], post_value('csrf'))) {
            form(403, tr('Обновите страницу и разрешите cookie.', 'Reload the page and allow cookies.'));
        }
        if (post_value('reset') === '1') {
            unset($_SESSION['challenge']);
        } elseif (isset($_SESSION['challenge'])) {
            verify_code();
        } elseif (isset($_POST['code'])) {
            form(422, tr('Код недействителен. Запросите новый.', 'Code expired. Request a new code.'));
        } else {
            request_code();
        }
        session_write_close();
        header('Location: ' . basename($file) . (english() ? '?lang=en' : ''), true, 303);
        exit;
    }
    if (($_SESSION['scores_until'] ?? 0) <= time()) {
        form();
    }
    session_write_close();
    $stream = fopen($file, 'rb');
    if (!$stream || fseek($stream, $offset) !== 0) {
        http_response_code(500);
        exit;
    }
    header('Content-Type: application/pdf');
    header('Content-Disposition: inline; filename="' . basename($file, '.php') . '"');
    header('Content-Length: ' . (filesize($file) - $offset));
    if ($method !== 'HEAD') {
        fpassthru($stream);
    }
    fclose($stream);
}
