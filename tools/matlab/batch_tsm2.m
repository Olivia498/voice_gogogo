function batch_tsm2(inDir, outDir, manifestPath, method, semLo, semHi, seedVal, hop, nWorkers, phaseLock)
%BATCH_TSM2 同 batch_tsm，但可指定 phaseLocking（0/1），method 支持 pv / wsola
%
%   batch_tsm2('D:\datasets\librispeech-wav','D:\datasets\libri-matlab-pvlock', ...
%              'D:\datasets\libri-matlab-pvlock\manifest.csv','pv',2,3,2022,80,0,1)

if nargin < 10 || isempty(phaseLock), phaseLock = 0; end
addpath(fullfile(fileparts(mfilename('fullpath')), '..', 'TSM'));
if ~exist(outDir, 'dir'), mkdir(outDir); end

files = dir(fullfile(inDir, '*.wav'));
N = numel(files);
if N == 0, error('目录里没有 wav: %s', inDir); end
fprintf('共 %d 个文件，method=%s，hop=%d，lock=%d，n={%d,%d}，seed=%d\n', ...
        N, method, hop, phaseLock, semLo, semHi, seedVal);

rng(seedVal);
semi = randi([semLo semHi], N, 1);

t0 = tic;
ok = false(N, 1);
speakers = cell(N, 1);
outPaths = cell(N, 1);
names = {files.name};
folders = {files.folder};
methodC = method; hopC = hop; lockC = phaseLock;

parfor (i = 1:N, nWorkers)
    inPath  = fullfile(folders{i}, names{i});
    outPath = fullfile(outDir, names{i});
    [ok(i), speakers{i}] = shift_one2(inPath, outPath, methodC, hopC, 100 * semi(i), lockC);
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


function [ok, speaker] = shift_one2(inPath, outPath, method, hop, cents, phaseLock)
ok = false; speaker = '';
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
            p.phaseLocking = phaseLock;
        case 'wsola'
            p.algTSM = @wsolaTSM;
            p.win = win(1024, 2);
            p.tolerance = 512;
        otherwise
            error('method 只能是 pv 或 wsola');
    end

    y = pitchShiftViaTSM(x, cents, p);
    pk = max(abs(y));
    if pk > 0.99, y = y * (0.99 / pk); end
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
