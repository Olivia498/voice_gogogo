function matlab_gen_ref(inWav, outWav, cents, algName, synHop, phaseLocking)
%MATLAB_GEN_REF  用官方 TSM Toolbox（MATLAB 原版）生成移调参考输出
%
%   matlab_gen_ref('in.wav','out.wav',300,'pv',80,0)

if nargin < 4 || isempty(algName), algName = 'pv'; end
if nargin < 5 || isempty(synHop), synHop = 80; end
if nargin < 6 || isempty(phaseLocking), phaseLocking = 0; end

addpath('C:\wsl\tsm_matlab');

[x, fsAudio] = audioread(inWav);
if size(x,2) > 1, x = mean(x,2); end

p.fsAudio = fsAudio;
p.synHop  = synHop;

switch lower(algName)
    case 'pv'
        p.algTSM = @pvTSM;
        p.win = win(2048,1);            % sin 窗（toolbox 默认）
        p.phaseLocking = phaseLocking;
    case 'wsola'
        p.algTSM = @wsolaTSM;
        p.win = win(1024,2);            % sin^2 = Hann 窗（toolbox 默认）
        p.tolerance = 512;
    otherwise
        error('algName 只能是 pv 或 wsola');
end

y = pitchShiftViaTSM(x, cents, p);
audiowrite(outWav, y, fsAudio);

fprintf('REF_OK %s | %+d cents | %s | hop=%d | lock=%d | %d -> %d samples\n', ...
    inWav, cents, algName, synHop, phaseLocking, length(x), length(y));
end
