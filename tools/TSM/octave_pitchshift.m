function octave_pitchshift(inWav, outWav, cents, algName, synHop)
%OCTAVE_PITCHSHIFT  用官方 TSM Toolbox 做移调，作为 Python 实现的参考基准
%
%   octave_pitchshift('in.wav', 'out.wav', 300, 'pv')
%   octave_pitchshift('in.wav', 'out.wav', -200, 'wsola', 80)
%
% algName: 'pv'（相位声码器，sin 窗）| 'wsola'（时域，Hann 窗）
% synHop : 论文 4.2 节设 80；toolbox 默认 512
%
% 注意：Octave 的 resample 第 4 个参数是 beta，MATLAB 是滤波器长度 n，
% 所以官方 pitchShiftViaTSM.m 里的 resample(yTsm,p,q,8) 在 Octave 下必须去掉第 4 个参数。

if nargin < 4 || isempty(algName), algName = 'pv'; end
if nargin < 5 || isempty(synHop), synHop = 80; end

pkg load signal
addpath(fileparts(mfilename('fullpath')));

[x, fsAudio] = audioread(inWav);
if size(x, 2) > 1, x = mean(x, 2); end

p.fsAudio = fsAudio;
p.synHop = synHop;
switch lower(algName)
  case 'pv'
    p.algTSM = @pvTSM;
    p.win = win(2048, 1);       % sin 窗（toolbox 默认）
    p.phaseLocking = 0;
  case 'wsola'
    p.algTSM = @wsolaTSM;
    p.win = win(1024, 2);       % sin^2 = Hann 窗（toolbox 默认）
    p.tolerance = 512;
  otherwise
    error('algName 只能是 pv 或 wsola');
end

y = pitchShiftViaTSM(x, cents, p);
audiowrite(outWav, y, fsAudio);

printf('OK %s | %+d cents | %s | hop=%d | %d -> %d samples\n', ...
       inWav, cents, algName, synHop, length(x), length(y));
end
