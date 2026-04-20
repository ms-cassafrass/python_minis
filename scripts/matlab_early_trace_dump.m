function matlab_early_trace_dump(abfPath, minisRepoPath, outputJsonPath)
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
detectionParameters.smoothWindowLite = 8;
detectionParameters.RTinterval = '10-90%';
detectionParameters.downGoing = false;
detectionParameters.voltageClamp = false;

filtering.state = 'on';
filtering.nSweeps = numSweeps;
filtering.excludedTimes.startPulse = [];
filtering.excludedTimes.endPulse = [];
filtering.filtfs = {'50, 150'};

V = dataProperties.sweep;
[filterV, ~] = filterMinis(V, dt, filtering, false);
smoothV = gsmooth(filterV, detectionParameters.smoothWindow, 3);
[~, origPeakIndexArray] = findpeaks(double(smoothV));

initt = dt*(0:length(V) - 1);
excludedT = [];
excludedIndices = round(excludedT/dt) + 1;
exclIndLogical = zeros(1, length(initt));
if ~isempty(excludedIndices)
    exclIndLogical(excludedIndices) = 1;
end
circ = detectionParameters.SWstart + round(detectionParameters.BLduration/dt);
response = ones(1, 1 + 2*circ);
excludedIndices = logical(conv(exclIndLogical, response, 'same'));
startupExclusionEnd = round((detectionParameters.SWstart + detectionParameters.refractoryPeriod)/dt - 1);
if startupExclusionEnd > 0
    excludedIndices(1:startupExclusionEnd) = true;
end
peaksToKeep = zeros(1, length(initt));
peaksToKeep(origPeakIndexArray) = 1;
peaksToKeep(logical(peaksToKeep) & excludedIndices) = 0;
initPeakIndexArray = find(logical(peaksToKeep));

sampleLimit = min(length(V), floor(40/dt) + 1);
origEarly = origPeakIndexArray(origPeakIndexArray <= sampleLimit);
initEarly = initPeakIndexArray(initPeakIndexArray <= sampleLimit);

payload.dt = dt;
payload.sample_limit = sampleLimit;
payload.start_time_ms = 0;
payload.end_time_ms = (sampleLimit - 1) * dt;
payload.startup_exclusion_end_index = startupExclusionEnd - 1;
payload.raw_first_40ms = V(1:sampleLimit);
payload.filtered_first_40ms = filterV(1:sampleLimit);
payload.smoothed_first_40ms = smoothV(1:sampleLimit);
payload.excluded_mask_first_40ms = excludedIndices(1:sampleLimit);
payload.orig_peak_indices_first_40ms = origEarly - 1;
payload.init_peak_indices_first_40ms = initEarly - 1;
payload.orig_peak_times_first_40ms = (origEarly - 1) * dt;
payload.init_peak_times_first_40ms = (initEarly - 1) * dt;

jsonText = jsonencode(payload);
fid = fopen(outputJsonPath, 'w');
fprintf(fid, '%s', jsonText);
fclose(fid);
end
