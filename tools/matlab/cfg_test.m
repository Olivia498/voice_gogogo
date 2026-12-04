function cfg_test(subsetTxt, manifestCsv, baseOut)
%CFG_TEST 控制实验：synHop × resample 滤波长度 四组对照
%
%   cfg_test('C:\wsl\wer_subset.txt', 'D:\datasets\libri-matlab-pv\manifest.csv', 'D:\datasets\cfg_test')

addpath('C:\wsl\tsm_matlab');
if ~exist(baseOut, 'dir'), mkdir(baseOut); end

% --- 读子集 ---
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
fprintf('子集 %d 句\n', size(items, 1));

% --- 读 manifest 拿每句的半音数（与之前那次一致） ---
semiMap = containers.Map();
fid = fopen(manifestCsv, 'r');
fgetl(fid);   % 表头
while true
    ln = fgetl(fid);
    if ~ischar(ln), break; end
    parts = strsplit(ln, ',');
    if numel(parts) >= 3
        semiMap(parts{1}) = str2double(parts{3});
    end
end
fclose(fid);
fprintf('manifest 中 %d 条移调记录\n', semiMap.Count);

configs = struct( ...
    'name',   {'A_hop80_f8', 'B_hop80_f40', 'C_hop512_f8', 'D_hop512_f40'}, ...
    'hop',    {80, 80, 512, 512}, ...
    'filt',   {8, 40, 8, 40});

for c = 1:numel(configs)
    cfg = configs(c);
    outDir = fullfile(baseOut, cfg.name);
    if ~exist(outDir, 'dir'), mkdir(outDir); end
    fprintf('\n=== %s (hop=%d, filt=%d) ===\n', cfg.name, cfg.hop, cfg.filt);
    t0 = tic;
    n_ok = 0;
    for i = 1:size(items, 1)
        uttId = items{i, 1};
        inPath = items{i, 2};
        if ~isKey(semiMap, uttId), continue; end
        cents = 100 * semiMap(uttId);
        try
            [x, fs] = audioread(inPath);
            if size(x, 2) > 1, x = mean(x, 2); end
            y = shift_cfg(x, cents, fs, cfg.hop, cfg.filt);
            audiowrite(fullfile(outDir, [uttId '.wav']), y, fs);
            n_ok = n_ok + 1;
        catch ME
            fprintf('  [失败] %s: %s\n', uttId, ME.message);
        end
    end
    fprintf('  %d/%d，用时 %.1f 秒\n', n_ok, size(items, 1), toc(t0));
end
fprintf('CFG_TEST_OK\n');
end


function y = shift_cfg(x, cents, fs, hop, filtLen)
%SHIFT_CFG 与 pitchShiftViaTSM 相同的流程，但 hop 与 resample 滤波长度可调
alpha = 2^(cents/1200);

p = struct();
p.fsAudio = fs;
p.synHop  = hop;
p.algTSM  = @pvTSM;
p.win     = win(2048, 1);
p.phaseLocking = 0;

yTsm = pvTSM(x, alpha, p);

[pq(1), pq(2)] = rat(fs / round(alpha * fs), 0.0001);
y = resample(yTsm, pq(1), pq(2), filtLen);

n = numel(x);
if numel(y) < n
    y = [y; zeros(n - numel(y), 1)];
else
    y = y(1:n);
end
pk = max(abs(y));
if pk > 0.99
    y = y * (0.99 / pk);
end
end
