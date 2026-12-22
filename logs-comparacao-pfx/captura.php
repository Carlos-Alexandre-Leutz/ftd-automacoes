<?php
// Captura o estado do banco após criar e editar um PFX, de forma normalizada (sem ids autoincrementais).
// Roda dentro de uma transação que é desfeita no final: nada é gravado.
chdir('/var/www');
require 'vendor/autoload.php';
$app = require 'bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();

$saida = ['rotulo' => getenv('ROTULO') ?: 'sem-rotulo'];
$sessao = Usuario::orderBy('id')->first();
Session::put('user', $sessao);
$us = Usuario::orderBy('id')->limit(8)->pluck('id')->toArray();
[$u1,$u2,$u3,$u4,$u5,$u6] = $us;
$saida['usuarios'] = $us;

DB::beginTransaction();
DB::enableQueryLog();

function norm_estado($admin, $pfx) {
  $etapas = Etapa::where('id_admin', $admin->id)->orderBy('posicao')->get();
  $nomeEtapa = [];
  foreach ($etapas as $e) $nomeEtapa[$e->id] = $e->posicao . ':' . $e->nome;
  $ids = array_keys($nomeEtapa);
  $r = [];
  $r['etapas'] = array_values($nomeEtapa);
  $r['prerequisitos'] = DB::table('etapasprerequisitos')->whereIn('id_etapa', $ids ?: [0])->get()
    ->map(fn($x) => ($nomeEtapa[$x->id_etapa] ?? '?') . ' <- ' . ($nomeEtapa[$x->id_etapa_prerequisito] ?? '?'))->sort()->values()->all();
  $r['status_por_etapa'] = DB::table('status')->whereIn('id_etapa', $ids ?: [0])->orderBy('id')->get()
    ->map(fn($x) => ($nomeEtapa[$x->id_etapa] ?? '?') . ' | ' . $x->posicao . ':' . $x->nome)->values()->all();
  $grupoNome = Grupo::withTrashed()->pluck('nome', 'id')->toArray();
  $r['etapa_grupos'] = DB::table('pfx_etapas_grupos')->where('id_pfx', $pfx->id)->get()
    ->map(fn($x) => ($nomeEtapa[$x->id_etapas] ?? '?') . ' -> ' . ($grupoNome[$x->id_grupos] ?? '?'))->sort()->values()->all();
  $nomesDosGrupos = DB::table('pfx_etapas_grupos')->where('id_pfx', $pfx->id)->pluck('id_grupos')->unique()->all();
  $r['usuarios_dos_grupos'] = DB::table('usuarios_grupos')->whereIn('id_grupo', $nomesDosGrupos ?: [0])->get()
    ->map(fn($x) => ($grupoNome[$x->id_grupo] ?? '?') . ' <- usuario ' . $x->id_usuario)->sort()->values()->all();
  $r['notificacoes'] = DB::table('pfx_notifications_permissions')->where('id_pfx', $pfx->id)->pluck('id_usuarios')->sort()->values()->all();
  $r['grupos_criados_dono_admin'] = Grupo::where('id_admin_owner', $admin->id)->pluck('nome')->sort()->values()->all();
  $r['admin_status'] = DB::table('admin_status')->where('id_admin', $admin->id)->pluck('id_status')->map(function ($sid) use ($nomeEtapa) {
      $s = Status::find($sid); return $s ? (($nomeEtapa[$s->id_etapa] ?? '?') . ' | ' . $s->nome) : '?'; })->sort()->values()->all();
  $r['historicos'] = DB::table('historicos')->where('id_admin', $admin->id)->orderBy('id')->pluck('descricao')->all();
  $r['logs'] = DB::table('logs')->where('id_admin', $admin->id)->orderBy('id')->get()
    ->map(fn($x) => $x->tipo_log . ' ' . preg_replace('/"id":\d+,?|"(created_at|updated_at)":"[^"]*",?/', '', $x->alteracoes))->values()->all();
  $r['getStepsAndUsers'] = array_map(fn($o) => ['nome' => $o->nome, 'posicao' => $o->posicao, 'grupos' => $o->grupos], Pfx::getStepsAndUsers($admin->id));
  $r['getIdsUsers_projeto'] = collect(Pfx::getIdsUsers($pfx->id))->sort()->values()->all();
  $porEtapa = [];
  foreach ($nomeEtapa as $id => $n) $porEtapa[$n] = collect(Pfx::getIdsUsers($id, 'etapa'))->sort()->values()->all();
  $r['getIdsUsers_por_etapa'] = $porEtapa;
  $r['etapas_iniciais'] = array_map(fn($e) => $e->posicao . ':' . $e->nome, Tipo::find($admin->id_tipo)->getArEtapaProxima(null, $admin->id));
  return $r;
}

try {
  $tipo = Tipo::whereFlag(Pfx::FLAG)->first();
  $admin = factory(Admin::class)->create(['id_tipo' => $tipo->id]);
  $pfx = factory(Pfx::class)->create(['id_admin' => $admin->id]);

  // ---- Cenário A: criar (como BaseController::_save no create) ----
  $etapasNovas = [
    ['nome' => 'Etapa A', 'grupos' => [$u1, $u2, $u3]],
    ['nome' => 'Etapa B', 'grupos' => [$u2, $u4]],
    ['nome' => 'Etapa C', 'grupos' => [$u1, $u1]],
    ['nome' => 'Etapa D', 'grupos' => []],
    ['nome' => 'Etapa E', 'grupos' => [$u5, $u6, $u3]],
  ];
  DB::flushQueryLog(); $t = microtime(true);
  foreach ($etapasNovas as $k => $it) Pfx::saveEtapaPfx($it, $admin->id_tipo, $admin->id, $k, 'create', $pfx);
  Admin::find($admin->id)->habilitarEtapasIni($admin->id);
  $saida['A_criar_metricas'] = ['queries' => count(DB::getQueryLog()), 'ms' => round((microtime(true)-$t)*1000)];
  $saida['A_criar'] = norm_estado(Admin::find($admin->id), $pfx);

  // ---- Cenário B: editar (como BaseController::_save no update) ----
  $existentes = Etapa::where('id_admin', $admin->id)->orderBy('posicao')->get();
  $edicao = [
    ['nome' => 'Etapa A', 'grupos' => [$u3, $u5]],          // remove u1,u2 / adiciona u5
    ['nome' => 'Etapa B', 'grupos' => [$u2, $u4, $u6]],     // adiciona u6
    ['nome' => 'Etapa C2', 'grupos' => []],                 // esvazia e renomeia
    ['nome' => 'Etapa D', 'grupos' => [$u1]],               // passa a ter usuário
    ['nome' => 'Etapa E', 'grupos' => [$u5, $u6, $u3]],     // igual
  ];
  DB::flushQueryLog(); $t = microtime(true);
  $erro = null;
  try {
    foreach ($existentes as $k => $e) {
      Etapa::find($e->id)->update(['nome' => $edicao[$k]['nome'], 'posicao' => $k + 1]);
      Pfx::alterGroupToSteps($edicao[$k], $e->id, $pfx);
    }
  } catch (Throwable $ex) { $erro = get_class($ex) . ': ' . substr($ex->getMessage(), 0, 220); }
  $saida['B_editar_metricas'] = ['queries' => count(DB::getQueryLog()), 'ms' => round((microtime(true)-$t)*1000), 'erro' => $erro];
  $saida['B_editar'] = norm_estado(Admin::find($admin->id), $pfx);
} catch (Throwable $ex) {
  $saida['ERRO_FATAL'] = get_class($ex) . ': ' . $ex->getMessage() . ' @ ' . $ex->getFile() . ':' . $ex->getLine();
}
DB::rollBack();
echo json_encode($saida, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), "\n";
