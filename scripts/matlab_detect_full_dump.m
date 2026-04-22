function matlab_detect_full_dump(abfPath, minisRepoPath, outputMatPath)
addpath(fullfile(minisRepoPath, 'source_code'));

dataProperties = loadABF(abfPath);
dt = dataProperties.dt;
numSweeps = dataProperties.hd.lActualEpisodes;

detectionParameters.sampleInterval = dt;
detectionParameters.SWstart = 10;
detectionParameters.BLduration = 2;
detectionParameters.refractoryPeriod = 2.5;
detectionParameters.Amplobound = 0.02;
detectionParameters.Ampupbound = 10;
detectionParameters.smoothWindow = round(1.5/dt);
detectionParameters.smoothWindowLite = detectionParameters.smoothWindow;
detectionParameters.RTinterval = '10-90%';

filtering.state = 'on';
filtering.nSweeps = numSweeps;
filtering.excludedTimes.startPulse = [];
filtering.excludedTimes.endPulse = [];
filtering.filtfs = {'50, 150'};

waveform.estimate = 0;
options.interactMode = false;
options.summaryPlot = false;
options.edit = false;
options.smooth = true;
options.SD = [0 0 0 0];

trace = dataProperties.sweep;
excludedT = [];
[minis, filterV, spectrum, waveformOut, ~, smoothV] = detectMinis(trace, excludedT, detectionParameters, filtering, waveform, 1, options);

save(outputMatPath, 'minis', 'filterV', 'smoothV', 'spectrum', 'dt', '-v7');
end
