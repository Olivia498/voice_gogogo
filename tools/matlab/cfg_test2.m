function cfg_test2(subsetTxt, manifestCsv, baseOut)
%CFG_TEST2 补充两组对照：E = PV 开相位锁定；F = WSOLA（时域）
addpath('C:\wsl\tsm_matlab');
if ~exist(baseOut, 'dir'), mkdir(baseOut); end

fid = fopen(subsetTxt, 'r');
items = {};
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    parts = strsplit(ln, sprintf('\t'));
    if numel(parts) >= 2
        items(end+1, :) = {parts{1}, parts{2}}; %#ok<AGROW>
    end
end
fclose(fid);

semiMap = containers.Map();
fid = fopen(manifestCsv, 'r');
fgetl(fid);
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    parts = strsplit(ln, ',');
    if numel(parts) >= 3
        semiMap(parts{1}) = str2double(parts{3});
    end
end
fclose(fid);

configs = struct( ...
    'name',  {'E_pv_lock', 'F_wsola'}, ...
    'alg',   {'pv', 'wsola'});

for c = 1:numel(configs)
    cfg = configs(c);
    outDir = fullfile(baseOut, cfg.name);
    if ~exist(outDir, 'dir'), mkdir(outDir); end
    fprintf('\n=== %s ===\n', cfg.name);
    t0 = tic; n_ok = 0;
    for i = 1:size(items, 1)
        uttId = items{i, 1};
        inPath = items{i, 2};
        if ~isKey(semiMap, uttId), continue; end
        cents = 100 * semiMap(uttId);
        try
            [x, fs] = audioread(inPath);
            if size(x, 2) > 1, x = mean(x, 2); end
            p = struct();
            p.fsAudio = fs; p.synHop = 80;
            if strcmp(cfg.alg, 'pv')
                p.algTSM = @pvTSM;
                p.win = win(2048, 1);
                p.phaseLocking = 1;          % 关键：开启相位锁定
            else
                p.algTSM = @wsolaTSM;
                p.win = win(1024, 2);
                p.tolerance = 512;
            end
            y = pitchShiftViaTSM(x, cents, p);
            n = numel(x);
            if numel(y) < n, y = [y; zeros(n - numel(y), 1)]; else, y = y(1:n); end
            pk = max(abs(y));
            if pk > 0.99, y = y * (0.99 / pk); end
            audiowrite(fullfile(outDir, [uttId '.wav']), y, fs);
            n_ok = n_ok + 1;
        catch ME
            fprintf('  [失败] %s: %s\n', uttId, ME.message);
        end
    end
    fprintf('  %d/%d，用时 %.1f 秒\n', n_ok, size(items, 1), toc(t0));
end
fprintf('CFG_TEST2_OK\n');
end
