<?php
/**
 * Закрытая библиотека blazhevich.tech — вход по белому списку e-mail.
 *
 * Единственный PHP-файл сайта: build.py копирует его как есть в site/library/index.php.
 * Раздаваемые файлы и список доступа лежат ВНЕ public_html и вне репозитория:
 *   <домен>/private/scores/*.pdf   файлы (обычные, расширение .pdf, без подпапок)
 *   <домен>/private/allow.txt      строка = адрес, «#» — комментарий
 * Порядок добавления — docs/LIBRARY.md.
 *
 * Синтаксис — PHP 7.4 (версия хостинга неизвестна): без match, str_contains,
 * именованных аргументов и расширений (mbstring не нужен). Ошибки наружу не показываются.
 */

declare(strict_types=1);

error_reporting(E_ALL);
ini_set('display_errors', '0');
ini_set('log_errors', '1');

const COOKIE_NAME = 'blz_gate';
const COOKIE_DAYS = 30;
const PRIVATE_DIR = __DIR__ . '/../../private';   // <домен>/private — рядом с public_html
const SCORES_DIR = PRIVATE_DIR . '/scores';
const ALLOW_FILE = PRIVATE_DIR . '/allow.txt';

/** Список доступа не читается: ответ 500, в лог — причина. */
final class GateUnavailable extends RuntimeException
{
}

// Любое предупреждение — исключение: страница не должна наполовину отработать.
set_error_handler(static function (int $no, string $message, string $file, int $line): bool {
    if (!(error_reporting() & $no)) {
        return false;   // вызов с @: стандартная обработка
    }
    if ($no === E_DEPRECATED || $no === E_USER_DEPRECATED) {
        error_log('library: deprecated: ' . $message);
        return true;
    }
    throw new ErrorException($message, 0, $no, $file, $line);
});

function h(string $s): string
{
    return htmlspecialchars($s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

function is_loopback(): bool
{
    $ip = (string)($_SERVER['REMOTE_ADDR'] ?? '');
    return $ip === '127.0.0.1' || $ip === '::1';
}

function is_https(): bool
{
    $https = strtolower((string)($_SERVER['HTTPS'] ?? ''));
    if ($https !== '' && $https !== 'off') {
        return true;
    }
    // TLS может заканчиваться раньше PHP (прокси хостинга, Cloudflare).
    $proto = strtolower(trim(explode(',', (string)($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? ''))[0]));
    if ($proto === 'https') {
        return true;
    }
    return strpos((string)($_SERVER['HTTP_CF_VISITOR'] ?? ''), '"scheme":"https"') !== false;
}

function security_headers(): void
{
    header('Cache-Control: no-store, private');
    header('X-Robots-Tag: noindex, nofollow');
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: no-referrer');
}

function load_allowlist(): array
{
    try {
        if (!is_file(ALLOW_FILE) || !is_readable(ALLOW_FILE)) {
            throw new RuntimeException('allow.txt is missing or unreadable');
        }
        $raw = file_get_contents(ALLOW_FILE);
        if ($raw === false) {
            throw new RuntimeException('allow.txt read failed');
        }
    } catch (Throwable $e) {   // в том числе ErrorException от open_basedir
        throw new GateUnavailable($e->getMessage(), 0, $e);
    }
    if (substr($raw, 0, 3) === "\xEF\xBB\xBF") {   // BOM
        $raw = substr($raw, 3);
    }
    $list = [];
    foreach (explode("\n", str_replace(["\r\n", "\r"], "\n", $raw)) as $line) {
        $address = strtolower(trim(explode('#', $line, 2)[0]));
        if ($address !== '') {
            $list[$address] = true;
        }
    }
    return $list;
}

function score_entries(): array
{
    $entries = @scandir(SCORES_DIR);
    if ($entries === false) {
        error_log('library: ' . SCORES_DIR . ' is unreadable');
        return [];
    }
    return $entries;
}

function list_scores(): array
{
    $names = [];
    foreach (score_entries() as $name) {
        $path = SCORES_DIR . '/' . $name;
        if ($name[0] === '.' || !is_file($path) || is_link($path)) {
            continue;
        }
        if (strtolower(pathinfo($name, PATHINFO_EXTENSION)) !== 'pdf') {
            continue;
        }
        $names[] = $name;
    }
    sort($names, SORT_NATURAL | SORT_FLAG_CASE);
    return $names;
}

function page_css(): string
{
    return 'body{margin:0;background:#e8dbbf;color:#2b2318;font:18px/1.5 Georgia,"Times New Roman",serif}'
        . 'main{max-width:34rem;margin:10vh auto;padding:0 1.25rem}'
        . 'h1{font-size:1.6rem;margin:0 0 .75rem}p{margin:0 0 1rem}'
        . 'label{display:block;margin-bottom:.35rem}input{font:inherit;padding:.4rem .5rem;min-width:16rem;'
        . 'max-width:100%;border:1px solid #8a7a5c;background:#f4ecd8;color:inherit}'
        . 'button{font:inherit;padding:.45rem 1rem;margin-left:.5rem;border:1px solid #8a7a5c;'
        . 'background:#5b4a2f;color:#f4ecd8;cursor:pointer}'
        . '.msg{padding:.6rem .8rem;border-left:3px solid #5b4a2f;background:#f4ecd8}'
        . '.scores{padding-left:1.25rem}.scores li{margin-bottom:.4rem;overflow-wrap:anywhere}'
        . 'a{color:#5b4a2f}';
}

function respond(int $status, string $title, string $body, array $extra = []): void
{
    http_response_code($status);
    header('Content-Type: text/html; charset=utf-8');
    security_headers();
    foreach ($extra as $line) {
        header($line);
    }
    echo '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        . '<meta name="viewport" content="width=device-width, initial-scale=1">'
        . '<meta name="robots" content="noindex,nofollow">'
        . '<title>' . h($title) . '</title><style>' . page_css() . '</style></head><body><main>'
        . $body . '</main></body></html>';
    exit;
}

function form_html(string $message = ''): string
{
    $msg = $message === '' ? '' : '<p class="msg" role="alert">' . $message . '</p>';
    return '<h1>Закрытая библиотека</h1>'
        . '<p>Доступ открыт по списку e-mail. Введите адрес, с которого вам открыли доступ.</p>'
        . $msg
        . '<form method="post" action=""><label for="email">E-mail</label>'
        . '<input id="email" name="email" type="email" autocomplete="email" maxlength="254" required>'
        . '<button type="submit">Войти</button></form>';
}

function list_html(string $email): string
{
    $items = '';
    foreach (list_scores() as $name) {
        $items .= '<li><a href="?f=' . rawurlencode($name) . '" rel="nofollow">' . h($name) . '</a></li>';
    }
    $body = '<h1>Закрытая библиотека</h1><p>Вы вошли как <strong>' . h($email)
        . '</strong>. Ссылки действуют, пока адрес есть в списке доступа.</p>';
    return $body . ($items === '' ? '<p>Файлов пока нет.</p>' : '<ul class="scores">' . $items . '</ul>');
}

function session_email(): ?string
{
    $email = $_SESSION['email'] ?? null;
    return is_string($email) && $email !== '' ? $email : null;
}

function revoke_session(): void
{
    $_SESSION = [];
    session_destroy();
    setcookie(COOKIE_NAME, '', ['expires' => time() - 3600, 'path' => '/library',
        'secure' => true, 'httponly' => true, 'samesite' => 'Lax']);
}

function reject_login(): void
{
    usleep(random_int(400000, 900000));   // перебор адресов замедляется
    respond(403, 'Доступ закрыт', form_html('Этого адреса нет в списке доступа. '
        . 'Если доступ должен быть — напишите владельцу сайта.'));
}

function send_file(string $name): void
{
    $path = SCORES_DIR . '/' . $name;
    // Точное совпадение (с учётом регистра) с записью каталога — и только прямой ребёнок:
    // «..», подпапки, ссылки и прочие файлы не проходят по построению, ничего «очищать» не нужно.
    if ($name === '' || strlen($name) > 255 || $name[0] === '.'
        || strpos($name, '/') !== false || strpos($name, '\\') !== false
        || !in_array($name, score_entries(), true)
        || strtolower(pathinfo($name, PATHINFO_EXTENSION)) !== 'pdf'
        || !is_file($path) || is_link($path)) {
        respond(404, 'Не найдено', '<p class="msg">Файл не найден.</p>');
    }
    $size = filesize($path);
    if ($size === false) {
        throw new RuntimeException('filesize failed');
    }
    session_write_close();   // параллельные скачивания не ждут друг друга
    http_response_code(200);
    header('Content-Type: application/pdf');
    header('Content-Length: ' . $size);
    header('Content-Disposition: attachment; filename="score.pdf"; filename*=UTF-8\'\'' . rawurlencode($name));
    security_headers();
    while (ob_get_level() > 0) {   // буфер хостинга не должен копить файл в памяти
        ob_end_clean();
    }
    set_time_limit(0);
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'HEAD') {
        readfile($path);
    }
    exit;
}

function handle_post(): void
{
    $list = load_allowlist();
    $email = $_POST['email'] ?? null;
    if (!is_string($email) || strlen($email) > 254) {
        reject_login();
    }
    $email = strtolower(trim($email));
    if ($email === '' || strpos($email, '@') === false || !isset($list[$email])) {
        reject_login();
    }
    session_start();            // отказ cookie не ставит: сессия заводится только после проверки
    session_regenerate_id(true);   // новый идентификатор после входа
    $_SESSION['email'] = $email;
    respond(200, 'Библиотека', list_html($email));
}

function handle_get(): void
{
    $email = session_email();
    if ($email !== null) {
        $list = load_allowlist();   // адрес убрали из списка — сессия гасится
        if (!isset($list[$email])) {
            revoke_session();
            $email = null;
        }
    }
    if (array_key_exists('f', $_GET)) {
        if ($email === null) {
            respond(403, 'Доступ закрыт', form_html('Файлы доступны после входа.'));
        }
        if (!is_string($_GET['f'])) {
            respond(403, 'Доступ закрыт', form_html('Некорректный запрос.'));
        }
        send_file($_GET['f']);
    }
    respond(200, 'Библиотека', $email === null ? form_html() : list_html($email));
}

function redirect_https(): void
{
    $host = (string)($_SERVER['HTTP_HOST'] ?? '');
    if (!preg_match('/^[a-z0-9.-]+(:[0-9]{1,5})?$/i', $host)) {
        respond(400, 'Ошибка', '<p class="msg">Некорректный запрос.</p>');
    }
    $uri = str_replace(["\r", "\n"], '', (string)($_SERVER['REQUEST_URI'] ?? '/library/'));
    respond(301, 'Перенаправление', '<p class="msg">Продолжение по защищённому адресу.</p>',
        ['Location: https://' . $host . $uri]);
}

function respond_error(Throwable $e): void
{
    error_log('library: ' . get_class($e) . ': ' . $e->getMessage()
        . ' (' . $e->getFile() . ':' . $e->getLine() . ')');
    if (headers_sent()) {
        exit;   // ответ уже начат (выдача файла) — менять нельзя
    }
    $text = $e instanceof GateUnavailable ? 'Список доступа недоступен.' : 'Сервис временно недоступен.';
    respond(500, 'Ошибка', '<p class="msg">' . $text . '</p>');
}

function configure_session(): void
{
    session_name(COOKIE_NAME);
    ini_set('session.use_strict_mode', '1');
    ini_set('session.use_only_cookies', '1');
    ini_set('session.gc_maxlifetime', (string)(COOKIE_DAYS * 86400));
    session_set_cookie_params(['lifetime' => COOKIE_DAYS * 86400, 'path' => '/library',
        'secure' => true, 'httponly' => true, 'samesite' => 'Lax']);
}

try {
    if (!is_https() && !is_loopback()) {
        redirect_https();   // иначе Secure-cookie не встанет и после входа снова форма
    }
    configure_session();
    $cookie = $_COOKIE[COOKIE_NAME] ?? null;
    if (is_string($cookie) && ($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
        session_start();   // анонимному посетителю сессия не нужна; для POST её заводит handle_post()
    }
    $method = (string)($_SERVER['REQUEST_METHOD'] ?? 'GET');
    if ($method === 'POST') {
        handle_post();
    } elseif ($method === 'GET' || $method === 'HEAD') {
        handle_get();
    } else {
        respond(405, 'Ошибка', '<p class="msg">Метод не поддерживается.</p>', ['Allow: GET, POST, HEAD']);
    }
} catch (Throwable $e) {
    respond_error($e);
}
