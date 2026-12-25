function batch_tsm_signed(inDir, outDir, manifestPath, method, semLo, semHi, seedVal, hop, nWorkers)
% BATCH_TSM_SIGNED 论文 4.2 节逐句随机移调，符号（升/降）也随机。
%
%   batch_tsm_signed('D:\datasets\vctk-wav', 'D:\datasets\vctk-pv23s', ...
%                    'D:\datasets\vctk-pv23s\manifest.csv', 'pv', 2, 3, 2022, 80, 0)
%
% 每句 n = ±randi([semLo, semHi])，等概率取正/负。
% method : 'pv'（相位声码器，sin 窗 2048）| 'wsola'（时域，Hann 窗 1024）

addpath(fullfile(fileparts(mfilename('fullpath')), '..', 'TSM'));
if ~exist(outDir, 'dir'), mkdir(outDir); end

files = dir(fullfile(inDir, '*.wav'));
N = numel(files);
if N == 0, error('目录里没有 wav: %s', inDir); end
fprintf('共 %d 个文件，method=%s，hop=%d，|n|∈{%d,%d}，正负随机，seed=%d，workers=%d\n', ...
        N, method, hop, semLo, semHi, seedVal, nWorkers);

% 固定随机序列：先抽 |n|，再抽符号（-1 / +1）
rng(seedVal);
mag = randi([semLo semHi], N, 1);
sgn = 2 * randi([0 1], N, 1) - 1;
semi = mag .* sgn;
fprintf('升调 %d 句，降调 %d 句\n', sum(semi > 0), sum(semi < 0));

t0 = tic;
ok = false(N, 1);
speakers = cell(N, 1);
outPaths = cell(N, 1);
names = {files.name};
folders = {files.folder};
methodC = method;
hopC = hop;

parfor (i = 1:N, nWorkers)
    inPath  = fullfile(folders{i}, names{i});
    outPath = fullfile(outDir, names{i});
    [ok(i), speakers{i}] = shift_one(inPath, outPath, methodC, hopC, 100 * semi(i));
    if ok(i), outPaths{i} = outPath; end
end

elapsed = toc(t0);
fprintf('完成 %d/%d，用时 %.1f 秒（%.2f 秒/句）\n', sum(ok), N, elapsed, elapsed / max(sum(ok), 1));

fid = fopen(manifestPath, 'w');
fprintf(fid, 'utt_id,speaker,semitones,method,in_path,out_path\n');
for i = 1:N
    if ~ok(i), continue; end
    [~, stem, ~] = fileparts(names{i});
    fprintf(fid, '%s,%s,%d,%s,%s,%s\n', stem, speakers{i}, semi(i), methodC, ...
            fullfile(folders{i}, names{i}), outPaths{i});
end
fclose(fid);
fprintf('manifest: %s\n', manifestPath);
fprintf('BATCH_OK %d\n', sum(ok));
end


function [ok, speaker] = shift_one(inPath, outPath, method, hop, cents)
ok = false;
speaker = '';
try
    [x, fsAudio] = audioread(inPath);
    if size(x, 2) > 1, x = mean(x, 2); end

    p = struct();
    p.fsAudio = fsAudio;
    p.synHop  = hop;
    switch lower(method)
        case 'pv'
            p.algTSM = @pvTSM;
            p.win = win(2048, 1);
            p.phaseLocking = 0;
        case 'wsola'
            p.algTSM = @wsolaTSM;
            p.win = win(1024, 2);
            p.tolerance = 512;
        otherwise
            error('method 只能是 pv 或 wsola');
    end

    y = pitchShiftViaTSM(x, cents, p);
    pk = max(abs(y));
    if pk > 0.99
        y = y * (0.99 / pk);
    end

    audiowrite(outPath, y, fsAudio);
    ok = true;

    [~, stem, ~] = fileparts(inPath);
    tok = regexp(stem, '^(p\d{3})_', 'tokens', 'once');
    if isempty(tok)
        parts = strsplit(stem, '-');
        speaker = parts{1};
    else
        speaker = tok{1};
    end
catch ME
    fprintf('  [失败] %s : %s\n', inPath, ME.message);
end
end
